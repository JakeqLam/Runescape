# OSRS skill icons

These 24 skill icons are local, read-only UI assets sourced from the Old School RuneScape Wiki on 2026-12-30 (Sailing added 2026-12-31).
They are not fetched at runtime; the application loads them from this folder and falls back to skill text if a file is missing.

## Source and licensing

- Source: Old School RuneScape Wiki file pages (e.g. https://oldschool.runescape.wiki/w/File:Strength_icon.png).
- Wiki file template: `{{Interface license|Skills}}` (game interface imagery).
- Wiki site license: CC BY-NC-SA 3.0 (https://creativecommons.org/licenses/by-nc-sa/3.0/), with additional Weird Gloop/Meta terms.
- RuneScape and Old School RuneScape are trademarks of Jagex Limited; the wiki content is used under the wiki's interface license.
- These files are game-derived interface assets and must be reviewed before any redistribution beyond this local repository/UI draft.
- No runtime network access is used. Icons are rendered at their source pixel dimensions (no smoothing/antialiasing) and fall back to text when unavailable.

## Verification

Each PNG was downloaded from its wiki image URL and verified as a valid PNG with dimensions matching the wiki API `imageinfo` metadata. A few files were served as Cloudflare-compressed variants (`cf-polished`); their byte size/SHA-1 differs from the wiki API original hash while the pixel dimensions match. The table records the downloaded file hash and the wiki API original hash.

| Skill | File | Size | Bytes | SHA-1 (downloaded) | Wiki original SHA-1 |
|---|---|---|---|---|---|
| agility | `agility.png` | 25x25 | 150 | `d7180adadf63dc165ac17938349ef7a40e450deb` | `f32a34a7de4dc623a886e8bfbbf0d0a9139aa11d` |
| attack | `attack.png` | 25x25 | 181 | `dc2eb270a42293bb665838cbd501e9170cc19597` | `9f7cb2712c64c336d801d6ca3ec51681920bdc0c` |
| construction | `construction.png` | 25x25 | 331 | `0a693393983f22bde204aeaa43500c32a9823fdb` | `0a693393983f22bde204aeaa43500c32a9823fdb` |
| cooking | `cooking.png` | 19x21 | 191 | `aad3eb9c297c66c9b8ba1a83ab726137d2628807` | `cd2696a418f3d4042f65720c7ac8946f5691cd72` |
| crafting | `crafting.png` | 24x22 | 206 | `b3566d9851d98d74f1bbb7205a16bfa20e8cb414` | `b3566d9851d98d74f1bbb7205a16bfa20e8cb414` |
| defence | `defence.png` | 17x19 | 142 | `28b09640ad561815776761e052cb1ae08ba1bdcb` | `b6b4ba0879420c8148271cab3d00edaa5e37aaf6` |
| farming | `farming.png` | 25x23 | 271 | `fba6712e0bdbd847ed0a64fda713f24f0abe563a` | `50288fe247d64b80e9d02fe525ea16dc7045e326` |
| firemaking | `firemaking.png` | 23x23 | 223 | `ab9623e37639775f9c652783f1459e8abba25d3a` | `dd28a28e8b8e056251d80327f342872f2d53ee59` |
| fishing | `fishing.png` | 24x23 | 239 | `aa0ab2902e4fad71cc0f64b18c681b23aa81a7de` | `aa0ab2902e4fad71cc0f64b18c681b23aa81a7de` |
| fletching | `fletching.png` | 25x25 | 191 | `edbd3a4259d5a93d161f57870d5b8738eb5c5040` | `2428f9d19af18b02d7deda1bd11da65a087e5a71` |
| herblore | `herblore.png` | 25x17 | 188 | `9f5cc00ca7afe04417e8e5f9c079015dfbdb5f6b` | `3aaebb2096546c1d9b65116179ebf164035d2bb5` |
| hitpoints | `hitpoints.png` | 23x20 | 186 | `26c3fd42150e360424d37a5eb59e41b835916d46` | `d753f2a7fc3f474d647465e4a2e7a249067d61fd` |
| hunter | `hunter.png` | 22x23 | 217 | `d1c59eaaae7ef7bd97ad56d5fa36c3dfd408b0f7` | `848ba1466c00469f27679318a709bd9e244772c4` |
| magic | `magic.png` | 25x23 | 218 | `415cf086557421b213705c3b6400c2cb383a1594` | `cb71d2b110336acc07599f8a67c73b2922d450ca` |
| mining | `mining.png` | 23x23 | 194 | `b9cc02fad5839c56a8961f5ef67ae753606d3c65` | `db1906e74f7ea43fc3ab143f3cf9fecf1ff975a4` |
| prayer | `prayer.png` | 23x23 | 189 | `96e3640a95bc09446bb95507396f9eb742fe6a48` | `00681b877a6c65864abec33f46430172b89453b4` |
| ranged | `ranged.png` | 23x23 | 230 | `d6f9f19aef2910a00e3676d8baac0beeda2ec73e` | `eddf4787989778602b6bc7db4541dccca3808722` |
| runecraft | `runecraft.png` | 25x25 | 232 | `ad06483f4418a2caa0a78d530b1cff4c8f98b9e3` | `b4f13e53ce12f7ebf35a37dc430c4b3d7f899358` |
| sailing | `sailing.png` | 23x23 | 618 | `c7effe93c0db9f0e913eaa4a45b2433596ae2cda` | `9a0a28288f65a544e64089b1d05adfacc83dac30` |
| slayer | `slayer.png` | 23x24 | 256 | `db9744064ec4da636e163f4f7da871130b10299b` | `6e9b45a8368cad5ecc132cba9cfa0f9c53c3a554` |
| smithing | `smithing.png` | 19x19 | 193 | `b2740ae2723d5b1c9c9e0783f1242120ad25c579` | `4335d3f422bfd6930dd0f3279a847d79e59448cd` |
| strength | `strength.png` | 16x20 | 177 | `3e153af74d89b738365314496adaa17480cc5f25` | `d4298a55d4d87775b61c47553d4146973d424ccf` |
| thieving | `thieving.png` | 25x25 | 132 | `cb74e8120677816115e3ce65b9b55ed56580ef07` | `7093cfa46fc4819d4ce92c002591b5987dd07d7a` |
| woodcutting | `woodcutting.png` | 18x22 | 203 | `2890fc335f11f0f634a50511f8e8ade183c8f89a` | `60f0f4b646fd536c242027bd7830481570e1a1d6` |
