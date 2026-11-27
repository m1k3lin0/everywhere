"""Cinque modelli procedurali riutilizzati e raggruppati, senza asset esterni."""
from game_engine.core.vegetation import vegetation
from game_engine.core.vegetation_models import tree_model
from .landmarks import mesh_node



def build_vegetation(parent,scene):
    """Istanze di modelli condivisi, poi pochi batch statici per contenere le draw call."""
    root=parent.attachNewNode("vegetation")
    prototypes={}
    groups={}
    for instance in vegetation(scene):
        if instance.kind not in prototypes:
            group=root.attachNewNode(instance.kind)
            template=group.attachNewNode("template")
            for part in tree_model(instance.kind):template.attachNewNode(mesh_node(part))
            template.detachNode()
            prototypes[instance.kind]=template
            groups[instance.kind]=group
        pose=groups[instance.kind].attachNewNode("tree")
        prototypes[instance.kind].instanceTo(pose)
        pose.setPos(instance.x,instance.y,instance.z)
        pose.setScale(instance.size)
        pose.setH(instance.rotation)
        yield
    for group in groups.values():group.flattenStrong();yield
    root.setLightOff();root.setTwoSided(True)
