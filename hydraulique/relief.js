// Rasterisation orthographique du MNT. Chaque pixel visible conserve sa cellule
// source, utilisée à la fois pour colorer l'eau et pour interroger la coupe.
function sceneRelief(canvas, heights, size) {
  const context = canvas.getContext('2d');
  const count = size * size;
  const colors = new Uint8ClampedArray(count * 3);
  const shade = (x, y) => heights[Math.max(0, Math.min(size-1,y))*size+Math.max(0, Math.min(size-1,x))] / 100;
  for (let y=0; y<size; y++) for (let x=0; x<size; x++) {
    const h=shade(x,y), dx=(shade(x+1,y)-shade(x-1,y))/40, dy=(shade(x,y+1)-shade(x,y-1))/40;
    const light=Math.tanh((dx*.72+dy*.48)*8);
    const heightTint=Math.sqrt(Math.max(0,h)/55);
    const idx=3*(y*size+x);
    colors.set([91+62*heightTint+43*light,112+41*heightTint+44*light,99+23*heightTint+39*light],idx);
  }

  let angle=-.35, pitch=.67, zoom=1, magnify=6;
  let width=0,height=0,scale=1,dirty=true,cells,samples,buffer;
  function project(x,y,metres) {
    const a=x-size/2,b=y-size/2,cs=Math.cos(angle),sn=Math.sin(angle);
    return [width*.5+scale*(a*cs-b*sn),
      height*.52+scale*((a*sn+b*cs)*Math.sin(pitch)-metres*magnify/20*Math.cos(pitch))];
  }
  function geometry() {
    width=canvas.width;height=canvas.height;
    scale=Math.min(width/(size*1.41),height/(size*.99))*zoom;
    cells=new Int32Array(width*height).fill(-1);
    const sx=new Float32Array((size+1)**2),sy=new Float32Array(sx.length);
    for(let y=0;y<=size;y++) for(let x=0;x<=size;x++){
      const i=y*(size+1)+x;
      const h=(shade(x-1,y-1)+shade(x,y-1)+shade(x-1,y)+shade(x,y))/4;
      [sx[i],sy[i]]=project(x,y,h);
    }
    // Les quadrilatères sont peints du fond vers l'avant ; une ligne horizontale
    // au centre de chaque pixel donne une couverture sans joints entre mailles.
    const intersections=new Float32Array(4);
    for(let y=0;y<size;y++) for(let j=0;j<size;j++){
      const x=angle>=0?j:size-1-j, i=y*(size+1)+x;
      const corners=[i,i+1,i+size+2,i+size+1];
      const minY=Math.max(0,Math.ceil(Math.min(...corners.map(k=>sy[k]))-.5));
      const maxY=Math.min(height-1,Math.floor(Math.max(...corners.map(k=>sy[k]))-.5));
      for(let row=minY;row<=maxY;row++){
        let n=0;
        for(let edge=0;edge<4;edge++){
          const k=corners[edge],l=corners[(edge+1)%4],v=row+.5;
          if((sy[k]>v)===(sy[l]>v))continue;
          intersections[n++]=sx[k]+(v-sy[k])*(sx[l]-sx[k])/(sy[l]-sy[k]);
        }
        if(n<2)continue;
        const xs=intersections.subarray(0,n).sort();
        for(let edge=0;edge+1<n;edge+=2){
          const start=Math.max(0,Math.ceil(xs[edge]-.5)),end=Math.min(width,Math.ceil(xs[edge+1]-.5));
          if(end>start)cells.fill(y*size+x,row*width+start,row*width+end);
        }
      }
    }
    samples=new Uint32Array(count);
    buffer=context.createImageData(width,height);
    dirty=false;
  }
  function render(water,initial,contour){
    if(dirty||canvas.width!==width||canvas.height!==height)geometry();
    for(let i=0;i<count;i++){
      let r=colors[3*i],g=colors[3*i+1],b=colors[3*i+2];
      if(water[i]>=10){
        const t=Math.min(1,Math.log(water[i]/10)/Math.log(40));
        r=43+63*t;g=153+95*t;b=159+65*t;
      }
      if(contour&&initial[i]&&(!initial[i-1]||!initial[i+1]||!initial[i-size]||!initial[i+size])){
        r=244;g=184;b=97;
      }
      samples[i]=(255<<24)|(Math.round(b)<<16)|(Math.round(g)<<8)|Math.round(r);
    }
    const pixels=new Uint32Array(buffer.data.buffer);
    for(let i=0;i<pixels.length;i++)pixels[i]=cells[i]<0?0:samples[cells[i]];
    context.putImageData(buffer,0,0);
  }
  function pick(x,y){return cells?.[Math.floor(y)*width+Math.floor(x)]??-1}
  return {render,project,pick,
    orbit(dx,dy){angle=Math.min(.95,Math.max(-.95,angle+dx*.007));pitch=Math.max(.3,Math.min(1.48,pitch+dy*.005));dirty=true},
    dolly(delta){zoom=Math.max(.65,Math.min(2.7,zoom*Math.exp(-delta*.001)));dirty=true},
    relief(value){magnify=value;dirty=true},
    reset(){angle=-.35;pitch=.67;zoom=1;dirty=true},
    get angle(){return angle},get scale(){return scale},get pitch(){return pitch}
  };
}
