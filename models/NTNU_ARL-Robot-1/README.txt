NTNU ARL-Robot-1 UAV model

This is the airframe used by the Isaac Sim inspection scenes. It is not a DJI M350. The scene references arl_inspection_airframe.usdc from the UAV prim. The official source is the NTNU model included with Isaac Sim 6.2. Meshes, 26 solid-color materials, and physics parameters are embedded in USD and do not use external textures.

Source

- NVIDIA Isaac Sim 6.2 aerial robot assets: https://docs.isaacsim.omniverse.nvidia.com/6.2.0/assets/usd_assets_robots_aerial.html
- Official file directory: https://omniverse-content-production.s3-us-west-2.amazonaws.com/Assets/Isaac/6.2/Isaac/Robots/NTNU/ARL-Robot-1/
- Original robot project: https://github.com/ntnu-arl/robot_model
- License: BSD 3-Clause, copyright 2025 NTNU Autonomous Robots Lab. The full text is official_asset/LICENSE. Keep that license when redistributing. OmniPBR.mdl is an Isaac Sim and Omniverse shader name and is not included in this package.

Contents

- official_asset: direct Isaac reference root. The entry is arl_robot_1.usd, the default root prim is /lmf2, units are meters, and the up axis is Z.
- arl_inspection_airframe.usdc: the version used by the inspection scene. Four rotor sets are separated from the body mesh and rotate about their own rotor centers on Z. It references official_asset/configuration/arl_robot_1_base.usd with a relative path, so those files must keep their current relative locations.
- meshes/original_airframe.obj: complete triangle mesh grouped by material, for Blender, MeshLab, or another non-USD tool.
- meshes/separated_rotors.obj: rotors separated from the body. Object names identify front-left, front-right, rear-left, and rear-right.
