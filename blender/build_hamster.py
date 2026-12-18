"""Plush sitting hamster: near-sphere head+body, puffy cheek pouches.

    blender -b --factory-startup -P build_hamster.py
    PET_FULL=1 blender -b --factory-startup -P build_hamster.py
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
OUT = os.path.join(HERE, "out", "hamster")
os.makedirs(OUT, exist_ok=True)
importlib.reload(common)

_FL = common.default_fluff(count=1.0, size=0.82)
_FL = [f for f in _FL if f["on"] == "Head"] + [
    dict(on="Body", n=170, r=(0.034, 0.044), lift=0.14, squash=0.72,
         others=["Head", "Cheek"]),
    dict(on="Butt", n=50, r=(0.034, 0.044), lift=0.14, squash=0.72, skip="bottom",
         others=["Body"]),
    dict(on="Cheek", n=36, r=(0.03, 0.038), lift=0.12, squash=0.7,
         skip="front", others=["Head"]),
    dict(on="Belly", n=44, r=(0.028, 0.034), lift=0.14, squash=0.72,
         others=["Body"]),
]

CONFIG = {
    "species": "hamster",
    "seed": 23,
    "colors": {
        "fur": "#DFA94F", "white": "#FBF1DE", "ear": "#D49B45",
        "inner": "#F4AEB4", "nose": "#F29BA6", "mouth": "#7A4A3A",
        "blush": "#F3A3A8", "tooth": "#FFFDF8",
    },
    "parts": [
        dict(name="Body", c=(0, 0.03, 0.33), r=(0.35, 0.32, 0.33)),
        dict(name="Head", c=(0, -0.05, 0.56), r=(0.30, 0.27, 0.26)),
        # big round cheek pouches
        dict(name="Cheek", c=(0.195, -0.18, 0.44), r=(0.18, 0.15, 0.15), sym=True),
        dict(name="Butt", c=(0, 0.10, 0.10), r=(0.30, 0.22, 0.10)),
        dict(name="FrontLeg", c=(0.10, -0.21, 0.085), r=(0.05, 0.055, 0.06), sym=True),
        dict(name="FrontPaw", c=(0.10, -0.25, 0.028), r=(0.05, 0.058, 0.03),
             sym=True, paw="front"),
        dict(name="HindPaw", c=(0.21, -0.14, 0.028), r=(0.055, 0.075, 0.03),
             rot=(0, 0, 12), sym=True, paw="hind"),
        # cream muzzle + belly (Fur_White)
        dict(name="Muzzle", c=(0, -0.30, 0.455), r=(0.10, 0.05, 0.065), mat="white"),
        dict(name="Belly", c=(0, -0.14, 0.20), r=(0.15, 0.14, 0.13), mat="white"),
    ],
    "fluff": _FL,
    # small round ears with pink inside
    "ears": dict(x=0.19, y=-0.01, dir=(0.7, -0.15, 1.0), len=0.06, sink=0.035,
                 r0=0.058, r1=0.05, wide=1.05, thick=0.38, face=(0.25, -1, 0),
                 inner=(0.3, 0.95), inner_w=0.6),
    "tail": dict(type="ball", c=(0, 0.345, 0.09), r=0.035, fluff=10),
    "face": dict(eye_x=0.11, eye_z=0.555, eye_r=0.055, eye_tilt=0.22,
                 nose_z=0.49, nose_scale=0.8, mouth_z=0.463, mouth_scale=0.9,
                 blush_x=0.2, blush_z=0.475),
    "extras": {"teeth": {"scale": 1.8, "dz": 0.008, "lift": 0.007, "thick": 0.0065}},
    "collar": dict(z_front=0.335, z_back=0.43, axis_y=-0.03, rmax=0.40, width=0.028),
    "camera": dict(dist=3.7, tz=0.44),
}

if __name__ == "__main__":
    common.build_pet(CONFIG, OUT)
