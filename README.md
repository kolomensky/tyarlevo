# Тярлево

Roblox-игра на карте деревни Тярлево. Карта строится из данных OpenStreetMap.

## Карта

`tools/tyarlevo-map/` — генератор: OSM → Luau-чанки, которые строят карту в Roblox Studio.

```bash
cd tools/tyarlevo-map
python3 build.py                 # osm/*.json -> lua/chunk_*.lua
python3 run.py lua/chunk_*.lua   # отправить чанки в открытый Studio (нужен Studio MCP)
python3 -m unittest discover -p "test_*.py"   # тесты генератора
```

Свежие данные OSM: `./overpass.sh osm/q_data.txt osm/data.json` и `./overpass.sh osm/q_extra.txt osm/extra.json`.

Особенности пересборки:
- `chunk_000_setup` удаляет папку `workspace.Tyarlevo` целиком.
- `chunk_040_trees_*` не идемпотентны: повторный запуск удваивает лесные деревья.
- Группы `buildings`, `fences`, `props`, `street_trees`, `road_marks` очищают свою папку только в чанке `_00`: запускать группу целиком и по порядку.

## Данные

Картографические данные © участники OpenStreetMap, доступны по лицензии [ODbL](https://opendatacommons.org/licenses/odbl/). См. https://www.openstreetmap.org/copyright.
