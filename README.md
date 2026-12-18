# Isaac Sim UAV Scenes

This repository contains original Isaac Sim scene assets for UAV inspection experiments, plus a small set of offline checks.

The scenes use meters and a right-handed Z-up frame. They are built for visualization, static collision, and camera placement. They do not include a flight controller, navigation planner, or a complete scene-build pipeline.

## Scenes

- `scenes/container_terminal/container_terminal.usda` opens the container terminal. It includes the berth, quay cranes, yard cranes, container yard, harbor, vessel, and far-shore industrial area.
- `scenes/bridge_inspection/composed/under_bridge_inspection_scene.usda` opens the under-bridge inspection scene.
- `scenes/bridge_inspection/composed/hundred_meter_bridge_inspection_scene.usda` opens the 144 m three-span highway bridge inspection scene.

## UAV model

`models/NTNU_ARL-Robot-1` contains the NTNU ARL-Robot-1 aerial robot asset used by the inspection scenes. The official files remain under the BSD 3-Clause license in `models/NTNU_ARL-Robot-1/official_asset/LICENSE`.

`scenes/bridge_inspection/aircraft/civilian_quadcopter_metric_z_up.usda` is a simple original reference airframe for scene-scale checks.

## Checks

`tools/check_scene_references.py` verifies relative USDA asset references without launching Isaac Sim.

## License

Original scene assets, procedural textures, and tools in this repository are MIT licensed. See `LICENSE`.

The NTNU ARL-Robot-1 files keep their BSD 3-Clause license. The repository MIT license does not replace that license.
