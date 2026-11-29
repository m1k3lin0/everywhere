"""Sprite originali disegnati su griglia: dati RGBA esportabili a qualunque motore."""
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class SpriteSpec:
    """Dimensioni native e fotogrammi condivisi, tutti alla stessa scala di pixel."""
    width:int
    height:int
    frames:int


SPECS={'person':SpriteSpec(18,24,12),'helicopter':SpriteSpec(32,32,2),
       'airliner':SpriteSpec(40,40,2),'plane':SpriteSpec(40,40,2),'boat':SpriteSpec(24,32,2),'rocket':SpriteSpec(24,40,2)}
COLORS={'outline':(0,0,0,255),'skin':(246,192,126,255),'skin_shade':(206,139,84,255),
        'hair':(82,47,37,255),'shirt':(222,76,54,255),'shirt_light':(255,135,77,255),
        'shirt_shade':(161,47,49,255),'pants':(53,83,124,255),'pants_light':(87,121,153,255),
        'white':(245,231,187,255),'silver':(177,188,180,255),'glass':(69,139,167,255),
        'glass_light':(136,210,220,255),'green':(66,132,76,255),'green_light':(113,178,88,255),
        'metal':(91,106,108,255),'wood':(178,104,54,255),'wake':(154,214,229,255)}


@lru_cache(maxsize=24)
def sprite_frame(kind,frame=0):
    """Costruisce pochi pixel coordinati, contorno e ombre senza raster esterni."""
    spec=SPECS[kind];pixels={};frame%=spec.frames
    def rect(x0,y0,x1,y1,color):
        """Riempie una campitura della griglia con un colore di palette."""
        for y in range(max(0,y0),min(spec.height,y1+1)):
            for x in range(max(0,x0),min(spec.width,x1+1)):pixels[x,y]=COLORS[color]
    def line(x0,y0,x1,y1,color):
        """Rasterizza un tratto con passi interi, utile per ali e rotore."""
        count=max(abs(x1-x0),abs(y1-y0),1)
        for i in range(count+1):rect(round(x0+(x1-x0)*i/count),round(y0+(y1-y0)*i/count),round(x0+(x1-x0)*i/count),round(y0+(y1-y0)*i/count),color)
    if kind=='person':
        direction=frame//3;pose=frame%3
        rect(6,3,11,8,'skin');rect(6,2,11,4,'hair');rect(5,4,6,6,'hair')
        rect(10,6,11,8,'skin_shade');rect(5,10,12,15,'shirt')
        rect(5,10,7,12,'shirt_light');rect(11,12,12,15,'shirt_shade')
        arm=1 if pose==1 else -1 if pose==2 else 0
        rect(3,11+arm,4,15+arm,'skin');rect(13,11-arm,14,15-arm,'skin')
        rect(6,16,8,19+arm,'pants');rect(10,16,12,19-arm,'pants_light')
        rect(5,20+arm,8,21+arm,'outline');rect(10,20-arm,13,21-arm,'outline')
        if direction==0:
            rect(6,3,11,7,'hair');rect(7,3,9,3,'skin_shade')
        elif direction in (1,3):
            rect(6,3,8,6,'hair');rect(10,6,12,7,'skin');rect(11,5,11,5,'outline')
            if direction==3:pixels={(spec.width-1-x,y):color for (x,y),color in pixels.items()}
        else:
            rect(7,6,7,6,'outline');rect(10,6,10,6,'outline')

    elif kind=='helicopter':
        rect(13,7,18,22,'green');rect(12,11,19,18,'green')
        rect(13,7,17,11,'glass');rect(13,7,15,8,'glass_light')
        rect(13,13,14,20,'green_light');rect(15,21,16,28,'green')
        rect(13,27,18,28,'shirt_light')
        line(10,14,10,23,'metal');line(21,14,21,23,'metal')
        if frame==0:rect(2,14,29,15,'metal');rect(3,14,13,14,'silver')
        else:line(6,4,25,25,'metal');line(7,4,14,12,'silver')
        rect(14,14,17,16,'white')
    elif kind in ('plane','airliner'):
        rect(18,4,21,33,'white');rect(17,9,22,28,'white')
        rect(18,4,19,28,'silver');rect(19,8,21,13,'glass');rect(20,8,21,9,'glass_light')
        for y in range(15,24):
            spread=max(3,18-(y-20)**2//2)
            rect(20-spread,y,19+spread,y,'white' if y<21 else 'silver')
        rect(3,20,5,22,'shirt');rect(34,20,36,22,'shirt')
        rect(12,30,27,32,'silver');rect(18,32,21,35,'shirt')
        if frame==0:rect(14,3,25,3,'metal')
        else:rect(19,1,20,5,'metal')
        if kind=='airliner':
            rect(18,14,21,29,'white');rect(18,29,21,34,'glass')
            rect(8,22,11,25,'metal');rect(28,22,31,25,'metal')
    elif kind=='rocket':
        for y in range(3,29):
            half=min(5,max(1,(y-1)//3))
            rect(12-half,y,11+half,y,'white')
        rect(8,12,9,27,'silver');rect(10,12,13,17,'glass')
        rect(10,12,11,13,'glass_light');rect(7,24,16,28,'shirt')
        line(6,22,3,30,'shirt');line(17,22,20,30,'shirt')
        rect(9,30,14,33+frame*3,'shirt_light');rect(11,30,12,35+frame*2,'white')
    elif kind=='boat':
        for y in range(4,28):
            half=min(7,max(1,(y-2)//2))
            rect(12-half,y,11+half,y,'white')
        rect(6,16,7,25,'silver');rect(9,11,14,24,'wood')
        rect(9,12,14,16,'glass');rect(9,12,10,14,'glass_light')
        rect(9,20,14,23,'shirt_light');rect(10,25,13,27,'metal')
        rect(6+frame,29,9+frame,29,'wake');rect(15-frame,30,18-frame,30,'wake')
    # Un bordo scuro comune lega le sagome allo stile della mappa.
    outline={}
    for x,y in pixels:
        for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
            q=(x+dx,y+dy)
            if q not in pixels and 0<=q[0]<spec.width and 0<=q[1]<spec.height:outline[q]=COLORS['outline']
    outline.update(pixels)
    return tuple(tuple(outline.get((x,y),(0,0,0,0)) for x in range(spec.width)) for y in range(spec.height))


def animation_frame(kind,elapsed,moving):
    """Camminata e scia solo in movimento; rotore ed elica restano animati anche da fermi."""
    if kind=='person':return 1+int(elapsed*7)%2 if moving else 0
    if kind=='boat':return int(elapsed*5)%2 if moving else 0
    return int(elapsed*(12 if kind=='helicopter' else 9))%2
