"""Plush sitting ginger cat: forehead stripes, whiskers, toe-bean pads.

    blender -b --factory-startup -P build_cat.py
    PET_FULL=1 blender -b --factory-startup -P build_cat.py
"""
import importlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# repo 佈局：common.py 與本檔同在 blender/ → 從本資料夾 import（原始工作區是 blender-pets/<物種>/ 往上一層）
sys.path.insert(0, HERE)
import common  # noqa: E402
# 產出（渲染圖、<物種>.glb、<物種>-lite.glb）寫到 blender/out/<物種>/（已 .gitignore）；
# 試玩版要用的 lite 模型確認後再手動複製到 ../assets/
OUT = os.path.join(HERE, "out", "cat")
os.makedirs(OUT, exist_ok=True)
importlib.reload(common)

CONFIG = {
    "species": "cat",
    "seed": 43,
    "colors": {
        "fur": "#E8892E", "white": "#FBF4EA", "ear": "#E0822A",
        "inner": "#F4AEB4", "nose": "#F08A9A", "mouth": "#7A4A3A",
        "blush": "#F3A3A8", "tail_tip": "#B85418", "stripe": "#B85418",
        "whisker": "#F4EEE6", "pad": "#F0849F",
    },
    "parts": [
        dict(name="Head", c=(0, -0.06, 0.60), r=(0.31, 0.265, 0.28)),
        # orange full cheeks at the sides, white muzzle area in the middle
        dict(name="Cheek", c=(0.15, -0.19, 0.465), r=(0.155, 0.135, 0.13), sym=True),
        dict(name="Body", c=(0, 0.06, 0.18), r=(0.21, 0.19, 0.18), rot=(-8, 0, 0)),
        dict(name="Butt", c=(0, 0.11, 0.105), r=(0.24, 0.18, 0.105)),
        dict(name="FrontLeg", c=(0.082, -0.11, 0.09), r=(0.062, 0.06, 0.09), sym=True),
        dict(name="FrontPaw", c=(0.085, -0.17, 0.036), r=(0.068, 0.076, 0.042),
             sym=True, paw="front"),
        dict(name="Haunch", c=(0.17, 0.04, 0.10), r=(0.115, 0.15, 0.10),
             rot=(-15, 0, 0), sym=True),
        dict(name="HindPaw", c=(0.22, -0.09, 0.038), r=(0.064, 0.085, 0.04),
             rot=(0, 0, 10), sym=True, paw="hind"),
        # white muzzle area: boundary just under the nose
        dict(name="Jowl", c=(0, -0.19, 0.43), r=(0.17, 0.15, 0.08), mat="white"),
        dict(name="Muzzle", c=(0, -0.322, 0.445), r=(0.095, 0.058, 0.055), mat="white"),
        dict(name="Chest", c=(0, -0.10, 0.25), r=(0.19, 0.14, 0.155), mat="white"),
        dict(name="Belly", c=(0, -0.07, 0.14), r=(0.16, 0.12, 0.11), mat="white"),
    ],
    # shorter coat than the pom: same layout, smaller tufts
    "fluff": common.default_fluff(count=1.0, size=0.78),
    # triangular but blunt-tipped ears, pink inside
    "ears": dict(x=0.17, y=-0.04, dir=(0.5, -0.05, 1.0), len=0.11, sink=0.06,
                 r0=0.092, r1=0.04, taper=1.1, wide=1.3, thick=0.38,
                 face=(0.2, -1, 0), inner=(0.2, 0.85), inner_w=0.55),
    # tail: rump -> round the cat's left side -> curls UP along the flank,
    # blunt dark-orange tip at mid-body height
    "tail": dict(type="chain", side=1, steps=26, fluff=10, tip_frac=0.2,
                 pts=[(0.06, 0.24, 0.06), (0.22, 0.28, 0.07), (0.32, 0.12, 0.12),
                      (0.33, 0.0, 0.22), (0.30, -0.03, 0.31)],
                 radii=[0.05, 0.05, 0.05, 0.05, 0.053]),
    "face": dict(eye_x=0.11, eye_z=0.545, eye_r=0.06, eye_tilt=0.25,
                 nose_z=0.495, nose_scale=0.85, mouth_z=0.468,
                 blush_x=0.19, blush_z=0.47),
    "extras": {
        "stripes": [
            dict(x=0.0, z=0.805, w=0.010, l=0.034),
            dict(x=0.078, z=0.79, w=0.009, l=0.03, tilt=15),
            dict(x=-0.078, z=0.79, w=0.009, l=0.03, tilt=15),
        ],
        "whiskers": dict(x=0.075, z=0.475, len=0.17, back=0.03, radius=0.0022),
        "pads": dict(on="hind", scale=1.0, dz=0.0),
    },
    "collar": dict(z_front=0.29, z_back=0.37, axis_y=-0.04, rmax=0.33),
    "camera": dict(dist=3.75, tz=0.46),
}

if __name__ == "__main__":
    common.build_pet(CONFIG, OUT)
