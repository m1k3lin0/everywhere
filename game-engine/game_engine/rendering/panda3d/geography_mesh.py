"""Adattatori GPU piccoli per cartografia e proiezione sferica."""
from panda3d.core import Geom,GeomNode,GeomTriangles,GeomVertexData,GeomVertexFormat,GeomVertexWriter,Texture,Shader

def textured_mesh(name,faces):
    """Un UV per vertice, nel riferimento normalizzato della tile o del disco."""
    data=GeomVertexData(name,GeomVertexFormat.getV3t2(),Geom.UHStatic);data.setNumRows(len(faces)*3)
    position=GeomVertexWriter(data,'vertex');uv=GeomVertexWriter(data,'texcoord');triangles=GeomTriangles(Geom.UHStatic)
    for i,face in enumerate(faces):
        for x,y,z in face:position.addData3(x,y,z);uv.addData2(x,y)
        triangles.addVertices(i*3,i*3+1,i*3+2)
    geometry=Geom(data);geometry.addPrimitive(triangles);node=GeomNode(name);node.addGeom(geometry)
    return node

def rgba_texture(name,rgba):
    """Carica un array pronto: mipmap e filtro lineare per le sole mappe lontane, nessuna texture per frame."""
    texture=Texture(name);texture.setup2dTexture(rgba.shape[1],rgba.shape[0],Texture.TUnsignedByte,Texture.FRgba8)
    texture.setRamImageAs(rgba.tobytes(),'RGBA');texture.generateRamMipmapImages();texture.setMinfilter(Texture.FTLinearMipmapLinear);texture.setMagfilter(Texture.FTLinear)
    texture.setWrapU(Texture.WMRepeat if name=='earth-geography' else Texture.WMClamp);texture.setWrapV(Texture.WMClamp)
    return texture

GLOBE_VERTEX='''#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
out vec2 uv;
void main(){gl_Position=p3d_ModelViewProjectionMatrix*p3d_Vertex;uv=p3d_MultiTexCoord0;}
'''
GLOBE_FRAGMENT='''#version 130
uniform sampler2D p3d_Texture0;
uniform vec3 east;
uniform vec3 north;
uniform vec3 up;
in vec2 uv;
out vec4 color;
void main(){
 vec2 p=uv*2.0-1.0;float r=dot(p,p);if(r>1.0)discard;
 vec3 n=vec3(p,sqrt(max(0.0,1.0-r)));
 vec3 v=normalize(east*n.x+north*n.y+up*n.z);
 vec2 sampleUV=vec2(atan(v.y,v.x)/6.28318530718+0.5,asin(clamp(v.z,-1.0,1.0))/3.14159265359+0.5);
 vec3 ground=texture(p3d_Texture0,sampleUV).rgb;
 float light=0.68+0.32*max(0.0,dot(n,normalize(vec3(-0.4,0.5,1.0))));
 float rim=pow(1.0-n.z,4.0)*0.35;
 color=vec4(mix(ground*light,vec3(0.25,0.53,0.78),rim),1.0);
}
'''

def globe_shader():
    """Proietta la sfera su un solo quad: curvatura reale, nessun pianeta 3D pesante."""
    return Shader.make(Shader.SL_GLSL,GLOBE_VERTEX,GLOBE_FRAGMENT)
