"""Palette del gioco: soli dati RGB/RGBA, riutilizzabili anche senza Panda3D.

Le tinte moltiplicano le texture esistenti. Modificare questo modulo e riavviare
il gioco per cambiare stile, senza toccare dataset, fisica o geometrie.
"""

PALETTE_VERSION = "handheld-prefabs-6"

# Il fondo cittadino rimane neutro: il verde appartiene a parchi e paesaggio.
PAVEMENT_COLOR = (.77, .75, .68, 1)
SIDEWALK_COLOR = (.86, .82, .71, 1)
SQUARE_COLOR = (.89, .82, .66, 1)
GRASS_COLOR = (.37, .84, .17, 1)
WATER_COLOR = (.12, .53, 1., 1)

# Sei quote corrispondono alla scala altimetrica del builder. Qui cambia
# soltanto il materiale: ombreggiatura e quote del DEM restano indipendenti.
TERRAIN_COLORS = ((.22,.66,.14), (.39,.82,.20), (.56,.79,.29),
                  (.76,.73,.54), (.85,.85,.78), (.97,.97,.94))

TILE_ROOF_COLORS = ((.94,.46,.24,1), (.85,.36,.21,1), (.98,.59,.30,1))
FLAT_ROOF_COLOR = (.72,.79,.80,1)
ROOF_COLOR = (.90,.72,.50,1)
WALL_LIGHT = (.88,.81,.66,1)
WALL_DARK = (.66,.60,.48,1)
FOUNDATION_COLOR = (.71,.65,.53,1)
ROOF_EDGE_COLOR = (0,0,0,1)
SHADOW_COLOR = (.20,.22,.24,.16)
URBAN_EDGE_COLOR = (.82,.80,.71,1)
ROAD_MARKING_COLOR = (.99,.95,.76,1)

ROAD_COLORS = {
    "major": (.31,.35,.41,1), "local": (.53,.54,.51,1),
    "dirt": (.79,.62,.35,1), "gravel": (.80,.76,.61,1),
    "stone": (.85,.78,.62,1), "wood": (.72,.51,.28,1),
    "metal": (.63,.69,.72,1), "concrete": (.78,.80,.76,1),
}
TREE_COLORS = {
    "trunk": (.48,.32,.17,1), "conifer": (.08,.43,.17,1),
    "olive": (.48,.65,.29,1), "foliage": (.17,.65,.11,1),
}
LANDMARK_STONE = (.88,.78,.59,1)
LANDMARK_PALE = (.95,.91,.78,1)
LANDMARK_DARK = (.36,.30,.22,1)

FURNITURE_COLORS = {'metal':(.30,.38,.37,1),'wood':(.75,.46,.23,1),'lamp':(.99,.92,.58,1)}
BARRIER_COLORS = {'guard_rail':(.73,.78,.80,1),'fence':(.46,.47,.37,1),'wall':(.70,.65,.54,1)}
