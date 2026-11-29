"""Passaggio pixel art: palette breve, contorni di profondita e coste, nessun rumore."""
from panda3d.core import Shader
VERTEX='''#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform vec2 uvScale;
in vec4 p3d_Vertex;in vec2 p3d_MultiTexCoord0;out vec2 uv;
void main(){gl_Position=p3d_ModelViewProjectionMatrix*p3d_Vertex;uv=p3d_MultiTexCoord0*uvScale;}
'''
FRAGMENT='''#version 130
uniform sampler2D p3d_Texture0;
uniform sampler2D depthImage;
uniform vec2 texel;
uniform vec2 lensRange;
uniform float edgeMeters;
uniform float outlineStrength;
uniform float macroView;
in vec2 uv;out vec4 color;
float distanceAt(vec2 p){float d=texture(depthImage,p).r*2.0-1.0;return (2.0*lensRange.x*lensRange.y)/(lensRange.y+lensRange.x-d*(lensRange.y-lensRange.x));}
bool water(vec3 c){return c.b>c.r*1.35 && c.b>c.g*1.13 && c.b>0.25;}
void main(){
 vec4 c=texture(p3d_Texture0,uv);
 // La cartografia non usa il depth buffer: nessun contorno instabile o
 // nuova quantizzazione sulle sue texture mentre scorrono.
 if(macroView>0.5){color=c;return;}
 float z=distanceAt(uv);float centerDepth=texture(depthImage,uv).r;float depths[4];bool coast=false;
 vec2 offsets[4]=vec2[4](vec2(texel.x,0),vec2(-texel.x,0),vec2(0,texel.y),vec2(0,-texel.y));
 for(int i=0;i<4;i++){vec2 p=uv+offsets[i];depths[i]=texture(depthImage,p).r;coast=coast || (water(c.rgb)!=water(texture(p3d_Texture0,p).rgb));}
 float curvature=max(abs(depths[0]+depths[1]-2.0*centerDepth),abs(depths[2]+depths[3]-2.0*centerDepth));
 float meters=curvature*z*z*(lensRange.y-lensRange.x)/(lensRange.x*lensRange.y);
 bool closer=centerDepth<max(max(depths[0],depths[1]),max(depths[2],depths[3]));
 vec3 rgb=floor(c.rgb*31.0+0.5)/31.0;
 if(max(max(rgb.r,rgb.g),rgb.b)<.09)rgb=max(rgb,vec3(.18)*(1.0-outlineStrength));
 if((meters>edgeMeters*1.4 && closer && z<lensRange.y*.98) || coast)rgb=mix(rgb,vec3(0.0),outlineStrength);
 color=vec4(rgb,c.a);
}
'''

def pixel_shader():
    """Compila un unico filtro GPU alla risoluzione interna, senza filtri CPU per frame."""
    return Shader.make(Shader.SL_GLSL,VERTEX,FRAGMENT)
