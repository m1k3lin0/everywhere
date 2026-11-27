"""Appoggio di geometrie al terreno, senza motore grafico e senza alterare la fisica XY."""

from math import floor


def clip_polygon(points,a,b,c):
    """Ritaglia un poligono convesso nel semipiano a*x+b*y+c >= 0, interpolando Z."""
    result=[]
    previous=points[-1]
    old=a*previous[0]+b*previous[1]+c
    for current in points:
        value=a*current[0]+b*current[1]+c
        if (value>=0)!=(old>=0):
            t=old/(old-value)
            result.append(tuple(previous[k]+t*(current[k]-previous[k]) for k in range(3)))
        if value>=0:
            result.append(current)
        previous,old=current,value
    return result


def drape_faces(faces,terrain):
    """Ritaglia sulle celle e sulle diagonali: strade e ombre seguono esattamente la mesh."""
    if terrain is None:
        return faces
    xs,ys,h=terrain.xs,terrain.ys,terrain.heights
    sx,sy=float(xs[1]-xs[0]),float(ys[1]-ys[0])
    result=[]
    origin_x,origin_y=float(xs[0]),float(ys[0])
    def emit(polygon,i,j,upper):
        """Appoggia un poligono gia contenuto in un unico triangolo del terreno."""
        x0,y0=float(xs[i]),float(ys[j])
        a,b,c,d=(float(v) for v in (h[j,i],h[j,i+1],h[j+1,i+1],h[j+1,i]))
        gx,gy=((c-d)/sx,(d-a)/sy) if upper else ((b-a)/sx,(c-b)/sy)
        lifted=[(x,y,z+a+gx*(x-x0)+gy*(y-y0)) for x,y,z in polygon]
        for k in range(1,len(lifted)-1):
            p,q,r=lifted[0],lifted[k],lifted[k+1]
            area=(q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
            if abs(area)>1e-9:result.append((p,q,r))
    for face in faces:
        # Raccordi stradali e piccoli dettagli sono quasi sempre gia dentro una
        # faccia del terreno: evita sei ritagli per ciascuno di questi triangoli.
        cells=[(floor((p[0]-origin_x)/sx),floor((p[1]-origin_y)/sy)) for p in face]
        i,j=cells[0]
        if cells[0]==cells[1]==cells[2] and 0<=i<len(xs)-1 and 0<=j<len(ys)-1:
            diagonal=[(p[0]-float(xs[i]))/sx-(p[1]-float(ys[j]))/sy for p in face]
            if min(diagonal)>=0 or max(diagonal)<=0:
                emit(face,i,j,max(diagonal)<=0)
                continue
        left,right=min(p[0] for p in face),max(p[0] for p in face)
        bottom,top=min(p[1] for p in face),max(p[1] for p in face)
        i0=max(0,min(len(xs)-2,floor((left-xs[0])/sx)))
        i1=max(0,min(len(xs)-2,floor((right-xs[0])/sx)))
        j0=max(0,min(len(ys)-2,floor((bottom-ys[0])/sy)))
        j1=max(0,min(len(ys)-2,floor((top-ys[0])/sy)))
        for j in range(j0,j1+1):
            for i in range(i0,i1+1):
                x0,y0=float(xs[i]),float(ys[j])
                polygon=list(face)
                for a,b,c in ((1,0,-x0),(-1,0,x0+sx),(0,1,-y0),(0,-1,y0+sy)):
                    if not polygon:break
                    polygon=clip_polygon(polygon,a,b,c)
                if len(polygon)<3:continue
                for upper in (False,True):
                    sign=-1 if upper else 1
                    half=clip_polygon(polygon,sign/sx,-sign/sy,sign*(-x0/sx+y0/sy))
                    if len(half)<3:continue
                    emit(half,i,j,upper)
    return result


def building_base(building,terrain):
    """Sceglie una quota stabile dal perimetro per mantenere orizzontali tetti e piani."""
    if terrain is None:return 0.0
    ring=building.outer
    return float(terrain.height_at([p[0] for p in ring],[p[1] for p in ring]).max())


def foundation_faces(building,terrain,base):
    """Chiude il dislivello sotto le parti a terra, conservando cortili e passaggi sospesi."""
    if terrain is None:return []
    result=[]
    for volume in building.collision_shapes:
        for ring in (volume.outer,*volume.holes):
            for p,q in zip(ring,(*ring[1:],ring[0])):
                # Suddivide ai bordi delle celle per evitare fondazioni che tagliano il pendio.
                length=max(abs(q[0]-p[0]),abs(q[1]-p[1]))
                count=max(1,int(length/10)+1)
                for k in range(count):
                    a=tuple(p[c]+(q[c]-p[c])*k/count for c in (0,1))
                    b=tuple(p[c]+(q[c]-p[c])*(k+1)/count for c in (0,1))
                    ga,gb=float(terrain.height_at(*a)),float(terrain.height_at(*b))
                    result.extend((((a[0],a[1],ga),(*b,gb),(*b,base)),
                                   ((*a,ga),(*b,base),(*a,base))))
    return result
