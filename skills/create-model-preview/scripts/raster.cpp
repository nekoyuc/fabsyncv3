#include <cmath>
#include <algorithm>
extern "C" void raster(const float* v, const float* normals, int n, int w, int h, float* z, float* shade){
 for(int t=0;t<n;t++){
  const float* p=v+t*9; const float* no=normals+t*3;
  float area=(p[3]-p[0])*(p[7]-p[1])-(p[4]-p[1])*(p[6]-p[0]);
  if(std::abs(area)<1e-9f)continue;
  int x0=std::max(0,(int)std::floor(std::min({p[0],p[3],p[6]}))), x1=std::min(w-1,(int)std::ceil(std::max({p[0],p[3],p[6]})));
  int y0=std::max(0,(int)std::floor(std::min({p[1],p[4],p[7]}))), y1=std::min(h-1,(int)std::ceil(std::max({p[1],p[4],p[7]})));
  float nx=no[0],ny=no[1],nz=no[2]; if(nz<0){nx=-nx;ny=-ny;nz=-nz;}
  float light=.16f+.74f*std::max(0.f,-.55f*nx+.5f*ny+.669f*nz)+.14f*std::max(0.f,.7f*nx+.1f*ny+.707f*nz)+.04f*nz;
  light+=.07f*std::pow(std::max(0.f,-.301f*nx+.274f*ny+.914f*nz),28.f);
  for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){
   float a=((p[3]-x-.5f)*(p[7]-y-.5f)-(p[4]-y-.5f)*(p[6]-x-.5f))/area;
   float b=((p[6]-x-.5f)*(p[1]-y-.5f)-(p[7]-y-.5f)*(p[0]-x-.5f))/area;
   float c=1-a-b; if(a<-.00001f||b<-.00001f||c<-.00001f)continue;
   float d=a*p[2]+b*p[5]+c*p[8]; int i=y*w+x;
   if(d>z[i]){z[i]=d;shade[i]=light;}
  }
 }
}
