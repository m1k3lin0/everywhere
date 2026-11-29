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
    """Segue esattamente celle/diagonali del DEM, visitando solo le celle attraversate.

    Il ritaglio Y viene condiviso fra le celle della stessa riga. Il suo intervallo
    X evita di attraversare il rettangolo vuoto attorno a una striscia diagonale.
    """
    if terrain is None:return faces
    xs,ys,h=terrain.xs,terrain.ys,terrain.heights
    sx,sy=float(xs[1]-xs[0]),float(ys[1]-ys[0]);inv_x,inv_y=1/sx,1/sy
    origin_x,origin_y=float(xs[0]),float(ys[0]);last_x,last_y=float(xs[-1]),float(ys[-1])
    last_i,last_j=len(xs)-2,len(ys)-2
    result=[];planes={}
    def emit(polygon,i,j,upper):
        """Riusa i coefficienti della cella per tutti i frammenti dello stesso gruppo."""
        key=(i,j);cell=planes.get(key)
        if cell is None:
            x0,y0=float(xs[i]),float(ys[j])
            a,b,c,d=map(float,(h[j,i],h[j,i+1],h[j+1,i+1],h[j+1,i]))
            cell=(x0,y0,a,(b-a)*inv_x,(c-b)*inv_y,(c-d)*inv_x,(d-a)*inv_y);planes[key]=cell
        x0,y0,a,lx,ly,ux,uy=cell;gx,gy=(ux,uy) if upper else (lx,ly)
        lifted=[(x,y,z+a+gx*(x-x0)+gy*(y-y0)) for x,y,z in polygon]
        for k in range(1,len(lifted)-1):
            p,q,r=lifted[0],lifted[k],lifted[k+1]
            area=(q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
            if abs(area)>1e-9:result.append((p,q,r))
    for face in faces:
        cells=[(floor((p[0]-origin_x)/sx),floor((p[1]-origin_y)/sy)) for p in face]
        i,j=cells[0]
        if cells[0]==cells[1]==cells[2] and 0<=i<=last_i and 0<=j<=last_j:
            diagonal=[(p[0]-float(xs[i]))*inv_x-(p[1]-float(ys[j]))*inv_y for p in face]
            if min(diagonal)>=0 or max(diagonal)<=0:
                emit(face,i,j,max(diagonal)<=0);continue
        left,right=min(p[0] for p in face),max(p[0] for p in face)
        bottom,top=min(p[1] for p in face),max(p[1] for p in face)
        if right<origin_x or left>last_x or top<origin_y or bottom>last_y:continue
        j0=max(0,min(last_j,floor((bottom-origin_y)/sy)))
        j1=max(0,min(last_j,floor((top-origin_y)/sy)))
        for j in range(j0,j1+1):
            y0=float(ys[j]);row=list(face)
            if bottom<y0:row=clip_polygon(row,0,1,-y0)
            if len(row)<3:continue
            if top>y0+sy:row=clip_polygon(row,0,-1,y0+sy)
            if len(row)<3:continue
            row_left=min(p[0] for p in row);row_right=max(p[0] for p in row)
            if row_right<origin_x or row_left>last_x:continue
            i0=max(0,min(last_i,floor((row_left-origin_x)/sx)))
            i1=max(0,min(last_i,floor((row_right-origin_x)/sx)))
            for i in range(i0,i1+1):
                x0=float(xs[i]);polygon=row
                if row_left<x0:polygon=clip_polygon(polygon,1,0,-x0)
                if len(polygon)<3:continue
                if row_right>x0+sx:polygon=clip_polygon(polygon,-1,0,x0+sx)
                if len(polygon)<3:continue
                diagonal=[(p[0]-x0)*inv_x-(p[1]-y0)*inv_y for p in polygon]
                if min(diagonal)>=0:emit(polygon,i,j,False)
                elif max(diagonal)<=0:emit(polygon,i,j,True)
                else:
                    for upper in (False,True):
                        sign=-1 if upper else 1
                        half=clip_polygon(polygon,sign*inv_x,-sign*inv_y,sign*(-x0*inv_x+y0*inv_y))
                        if len(half)>=3:emit(half,i,j,upper)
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
