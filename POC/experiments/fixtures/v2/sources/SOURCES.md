# External source provenance — `v2` fixture set

All external sources were downloaded as 500px Wikimedia Commons thumbnails on **2026-12-25**
for local, offline research in `color_generalization_v1@1.0.0`. Every source is **CC0 1.0** or
**public domain** on Wikimedia Commons. Attribution/provenance is retained even where not legally
required. The exact file hashes are in `sources.json`.

| Local file | Commons file | Author / credit | License |
|---|---|---|---|
| `brick_wall.jpg` | [Brick Wall Building.jpg](https://commons.wikimedia.org/wiki/File:Brick_Wall_Building.jpg) | Bango Textures | CC0 1.0 |
| `ferns_brick.jpg` | [Moscow, ferns on a brick wall 05.jpg](https://commons.wikimedia.org/wiki/File:Moscow,_ferns_on_a_brick_wall_05.jpg) | Retired electrician | CC0 1.0 |
| `brick_closeup.jpg` | [Surfaces vertical brick wall closeup view.JPG](https://commons.wikimedia.org/wiki/File:Surfaces_vertical_brick_wall_closeup_view.JPG) | Tomwsulcer | CC0 1.0 |
| `green_grass.jpg` | [Green Grass 11.jpg](https://commons.wikimedia.org/wiki/File:Green_Grass_11.jpg) | Jothika Ratish | CC0 1.0 |
| `green_field.jpg` | [Green Grass Field.jpg](https://commons.wikimedia.org/wiki/File:Green_Grass_Field.jpg) | Frantzou Fleurine | CC0 1.0 |
| `gravel.jpg` | [Gravel Stones.jpg](https://commons.wikimedia.org/wiki/File:Gravel_Stones.jpg) | Saral Shots | CC0 1.0 |
| `stopmotion_claymation.jpg` | [Kuzmich clay animation still](https://commons.wikimedia.org/wiki/File:Animacion-con-plastilina-y-clay-animation-pelicula-Kuzmich-153.jpg) | Sviridov, Max (Max Sviridov Studios) | Public domain |
| `stopmotion_iguanodon.webp` | [Iguanodon from Fifty Million Years Ago.webp](https://commons.wikimedia.org/wiki/File:Iguanodon_from_Fifty_Million_Years_Ago.webp) | Service Film Corporation (1925) | Public domain |
| `stopmotion_production.jpg` | [Stop-motion production photo](https://commons.wikimedia.org/wiki/File:Michael_Joseph_McDonald_creating_stop-motion_animation_for_6,000_Waiting,_2019.jpg) | CopperHerons35 | CC0 1.0 |

## How the sources are used

- The photographic/stop-motion images are used as **real-image backgrounds** in composite fixtures.
- Target color regions are deterministic synthetic overlays so that ground-truth `target_mask`
  annotations are exact. No real stop-motion or photographic frame is claimed to contain the target
  objects in its source scene; the fixture metadata explicitly records `real_image_composite`.
- Fixtures may resize/crop, apply illumination/compression transforms, add synthetic shapes/decoys,
  and apply partial occlusion. These modifications are part of the fixture metadata.
- Target masks cover visible synthetic target pixels only; occluded target pixels are excluded.

## License note

The overall repository has no root license file at the time of this experiment. These external
files remain under their respective CC0/public-domain terms; they were not copied from GPL/upstream
codebases. If the repository is later distributed under another license, retain `sources.json`,
`SOURCES.md`, and this provenance notice.
