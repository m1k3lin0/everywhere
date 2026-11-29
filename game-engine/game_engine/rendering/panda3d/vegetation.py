"""Cinque modelli procedurali riutilizzati e raggruppati, senza asset esterni."""
from game_engine.core.vegetation import vegetation
from game_engine.core.vegetation_models import tree_model
from .landmarks import mesh_node



def build_vegetation(parent,scene,*,textures=None):
    """Istanze di modelli condivisi, poi pochi batch statici per contenere le draw call."""
    root=parent.attachNewNode("vegetation")
    # Ogni centro appartiene a una sola tile: conserva la chioma intera al bordo.
    root.setClipPlaneOff()
    prototypes={}
    groups={}
    for instance in vegetation(scene):
        if instance.kind not in prototypes:
            group=root.attachNewNode(instance.kind)
            templates=getattr(textures,"tree_templates",{}) if textures is not None else {}
            template=templates.get(instance.kind)
            if template is None:template=group.attachNewNode('template')
            if instance.kind not in templates:
                for part in tree_model(instance.kind):
                    visual=template.attachNewNode(mesh_node(part))
                    if textures is not None and part.name=="foliage":
                        from .textures import texture_mesh
                        texture_mesh(visual,textures.get("foliage"),2.5)
                template.detachNode()
                templates[instance.kind]=template
                if textures is not None:textures.tree_templates=templates
            prototypes[instance.kind]=template
            groups[instance.kind]=group
        pose=groups[instance.kind].attachNewNode("tree")
        prototypes[instance.kind].copyTo(pose)
        pose.setPos(instance.x,instance.y,instance.z)
        pose.setScale(instance.size)
        pose.setH(instance.rotation)
        yield
    for group in groups.values():group.flattenStrong();yield
    root.setLightOff();root.setTwoSided(True)
