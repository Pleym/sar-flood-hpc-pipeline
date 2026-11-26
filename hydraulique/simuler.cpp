// Grille carrée, fond fixe, flux aux faces (m²/s) et hauteurs aux centres (m).
#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <numeric>
#include <stdexcept>
#include <string>
#include <vector>

using Grille = std::vector<double>;
namespace fs = std::filesystem;
constexpr double g = 9.81;
constexpr double rugosite = 0.05;  // Manning, s/m^(1/3), hypothèse uniforme

struct Bassin {
    int nx, ny;
    double dx;
    Grille z, h, qx, qy, limite;
    Bassin(int w, int n, double maille)
        : nx(w), ny(n), dx(maille), z(w*n), h(w*n), qx(w*n), qy(w*n), limite(w*n) {}

    double volume() const {
        return std::accumulate(h.begin(), h.end(), 0.0)*dx*dx;
    }

    double face(int i, int j, double precedent, double dt) const {
        if (!std::isfinite(z[i]) || !std::isfinite(z[j]) || (h[i]+h[j] < 1e-7)) return 0;
        double si=z[i]+h[i], sj=z[j]+h[j];
        double hf=std::max(si,sj)-std::max(z[i],z[j]);
        if (hf < 1e-6) return 0;
        double frottement = g*rugosite*rugosite*std::abs(precedent)/std::pow(hf,7.0/3.0);
        return (precedent-dt*g*hf*(sj-si)/dx)/(1+dt*frottement);
    }

    void avancer(double dt) {
        // Bord externe et cellules sans altitude : flux nul.
        for (int y=0; y<ny; ++y) for (int x=0; x<nx; ++x) {
            int i=y*nx+x;
            if (x+1<nx) qx[i]=face(i,i+1,qx[i],dt);
            if (y+1<ny) qy[i]=face(i,i+nx,qy[i],dt);
        }
        // Limiteur conservatif : le donneur ne peut céder plus que son stock.
        for (int i=0; i<nx*ny; ++i) {
            double sortie=std::max(0.,qx[i])+std::max(0.,qy[i]);
            if (i%nx) sortie+=std::max(0.,-qx[i-1]);
            if (i>=nx) sortie+=std::max(0.,-qy[i-nx]);
            limite[i]=sortie>0 ? std::min(1.,h[i]*dx/(dt*sortie)) : 1.;
        }
        for (int i=0; i<nx*ny; ++i) {
            if (i%nx+1<nx) qx[i]*=limite[qx[i]>=0 ? i : i+1];
            if (i+nx<nx*ny) qy[i]*=limite[qy[i]>=0 ? i : i+nx];
        }
        for (int i=0; i<nx*ny; ++i) {
            double bilan=-qx[i]-qy[i];
            if (i%nx) bilan+=qx[i-1];
            if (i>=nx) bilan+=qy[i-nx];
            double suivant=h[i]+dt*bilan/dx;
            if (!std::isfinite(suivant) || suivant < -1e-10)
                throw std::runtime_error("Hauteur non physique");
            h[i]=std::max(0.,suivant);
        }
    }
};

void verifier() {
    Bassin b(21,13,20);
    for (int i=0;i<21*13;++i) {
        b.z[i]=0.5*(i%21)/21.;
        b.h[i]=1.-b.z[i];
    }
    Grille repos=b.h;
    for(int k=0;k<100;++k) b.avancer(1.);
    for(size_t i=0;i<repos.size();++i)
        if(std::abs(b.h[i]-repos[i])>1e-12) throw std::runtime_error("Lac au repos");
    Bassin canal(41,5,20);
    for (int i=0;i<41*5;++i) {
        if(i%41<8) canal.h[i]=.30;
        if(i%41==22) canal.z[i]=5.;
    }
    double stock=canal.volume();
    for(int k=0;k<400;++k) canal.avancer(1.);
    if(canal.h[2*41+10]<=0 || canal.h[2*41+23]!=0 || std::abs(canal.volume()-stock)>1e-7)
        throw std::runtime_error("Propagation, digue ou bilan");
    std::cout<<"Tests lac au repos, front sur sol sec, digue et conservation : OK\n";
}

Grille lire(const fs::path& chemin, size_t n) {
    std::vector<float> v(n);
    std::ifstream f(chemin,std::ios::binary);
    if(!f.read(reinterpret_cast<char*>(v.data()),n*sizeof(float)) || f.peek()!=EOF)
        throw std::runtime_error("Entrée invalide "+chemin.string());
    return Grille(v.begin(),v.end());
}

int main(int argc,char** argv) {
    try {
        verifier();
        if(argc==2 && std::string(argv[1])=="--test") return 0;
        if(argc!=6) throw std::runtime_error("Arguments : dossier taille debit_m3s pas_max_s sortie");
        fs::path data=argv[1], out=argv[5];
        int n=std::stoi(argv[2]);
        double debit=std::stod(argv[3]), dtmax=std::stod(argv[4]);
        if(n<2 || debit<0 || !(dtmax>0)) throw std::runtime_error("Paramètres invalides");
        fs::create_directories(out);
        Bassin b(n,n,20.);
        b.z=lire(data/"z.f32",n*n);
        auto seed=lire(data/"fraction.f32",n*n);
        double poids=std::accumulate(seed.begin(),seed.end(),0.);
        if(!(poids>0)) throw std::runtime_error("Masque U-Net vide");
        for(int i=0;i<n*n;++i) b.h[i]=.05*seed[i];
        const double initial=b.volume();
        std::ofstream csv(out/"bilan.csv");
        csv<<"secondes,volume_m3,apport_m3,residu_m3,surface_ha,profondeur_max_m\n"<<std::setprecision(13);
        double t=0, cumul=0;
        for(int frame=0;frame<=12;++frame) {
            double cible=frame*900.;
            while(t<cible-1e-10) {
                double hmax=*std::max_element(b.h.begin(),b.h.end());
                double dt=std::min({dtmax,cible-t,.35*b.dx/std::sqrt(g*std::max(.01,hmax))});
                // Apport idéal réparti sur l'emprise détectée, pendant les 90 premières minutes.
                double v=debit*std::max(0.,std::min(dt,5400.-t));
                if(v>0) for(int i=0;i<n*n;++i) b.h[i]+=v*seed[i]/(poids*b.dx*b.dx);
                cumul+=v;
                b.avancer(dt);
                t+=dt;
            }
            double stock=b.volume(),residu=stock-initial-cumul;
            if(std::abs(residu)>1e-7*std::max(1.,stock)) throw std::runtime_error("Bilan de volume");
            std::vector<float> image(b.h.begin(),b.h.end());
            std::ofstream f(out/(std::to_string(frame)+".f32"),std::ios::binary);
            if(!f.write(reinterpret_cast<const char*>(image.data()),image.size()*sizeof(float)))
                throw std::runtime_error("Écriture incomplète");
            size_t humides=std::count_if(b.h.begin(),b.h.end(),[](double x){return x>=.01;});
            csv<<t<<','<<stock<<','<<cumul<<','<<residu<<','<<humides*b.dx*b.dx/10000.
               <<','<<*std::max_element(b.h.begin(),b.h.end())<<'\n';
        }
        return 0;
    } catch(const std::exception& e) {
        std::cerr<<e.what()<<'\n'; return 1;
    }
}
