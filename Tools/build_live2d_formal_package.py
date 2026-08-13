#!/usr/bin/env python3
"""Build a source-pixel-first Live2D material package.

This is deliberately deterministic.  The visible pixels are copied from the
single source image and every formal layer is constrained by an explicit mask.
Small hidden fill shapes are simple, safe underlays or expression replacements;
they are never presented as an official hidden design.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Callable, Iterable

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageStat


CANVAS = (1024, 1536)
SOURCE_DEFAULT = Path(r"C:\Users\YQzQY\OneDrive\图片\已生成图像 1.png")
REQUESTED_OUTPUT = Path(r"C:\Users\YQzQY\OneDrive\图片\live2d\AyachiNeneDeskPet")
WORKSPACE_DEFAULT = Path(__file__).resolve().parents[1] / "artifacts" / "live2d"


BASE_DEFS: list[tuple[str, str, str, bool, str]] = [
    ("Head_Base", "头部皮肤底图", "face", True, "normal"),
    ("Face_Shadow", "面部基础阴影", "face", True, "normal"),
    ("Ear_L", "画面左侧耳朵", "face", True, "normal"),
    ("Ear_R", "画面右侧耳朵", "face", True, "normal"),
    ("Ear_Inner_L", "画面左侧耳朵内部", "face", True, "normal"),
    ("Ear_Inner_R", "画面右侧耳朵内部", "face", True, "normal"),
    ("Neck", "脖子", "face", True, "normal"),
    ("Neck_Shadow", "脖子阴影", "face", True, "normal"),
    ("Nose", "鼻子", "face", True, "normal"),
    ("Blush_L", "画面左侧腮红", "face", True, "normal"),
    ("Blush_R", "画面右侧腮红", "face", True, "normal"),
    ("Brow_L_Normal", "画面左侧正常眉毛", "eyes", True, "normal"),
    ("Brow_R_Normal", "画面右侧正常眉毛", "eyes", True, "normal"),
    ("Brow_L_Angry", "画面左侧生气眉毛", "eyes", False, "angry"),
    ("Brow_R_Angry", "画面右侧生气眉毛", "eyes", False, "angry"),
    ("Brow_L_Sad", "画面左侧委屈眉毛", "eyes", False, "sad"),
    ("Brow_R_Sad", "画面右侧委屈眉毛", "eyes", False, "sad"),
    ("EyeWhite_L", "画面左侧眼白", "eyes", True, "normal"),
    ("Iris_L", "画面左侧虹膜", "eyes", True, "normal"),
    ("Pupil_L", "画面左侧瞳孔", "eyes", True, "normal"),
    ("IrisGradient_L", "画面左侧虹膜渐变和纹理", "eyes", True, "normal"),
    ("HighlightMain_L", "画面左侧眼睛主高光", "eyes", True, "normal"),
    ("HighlightSub_L", "画面左侧眼睛副高光", "eyes", True, "normal"),
    ("UpperLash_L", "画面左侧上睫毛", "eyes", True, "normal"),
    ("LowerLash_L", "画面左侧下睫毛", "eyes", True, "normal"),
    ("UpperEyelid_L", "画面左侧上眼皮肤色覆盖层", "eyes", True, "normal"),
    ("EyelidLine_L", "画面左侧眼皮线", "eyes", True, "normal"),
    ("EyeShadow_L", "画面左侧眼窝和眼皮阴影", "eyes", True, "normal"),
    ("ClosedEye_L", "画面左侧普通闭眼线稿", "eyes", False, "closed_eye"),
    ("EyeWhite_R", "画面右侧眼白", "eyes", True, "normal"),
    ("Iris_R", "画面右侧虹膜", "eyes", True, "normal"),
    ("Pupil_R", "画面右侧瞳孔", "eyes", True, "normal"),
    ("IrisGradient_R", "画面右侧虹膜渐变和纹理", "eyes", True, "normal"),
    ("HighlightMain_R", "画面右侧眼睛主高光", "eyes", True, "normal"),
    ("HighlightSub_R", "画面右侧眼睛副高光", "eyes", True, "normal"),
    ("UpperLash_R", "画面右侧上睫毛", "eyes", True, "normal"),
    ("LowerLash_R", "画面右侧下睫毛", "eyes", True, "normal"),
    ("UpperEyelid_R", "画面右侧上眼皮肤色覆盖层", "eyes", True, "normal"),
    ("EyelidLine_R", "画面右侧眼皮线", "eyes", True, "normal"),
    ("EyeShadow_R", "画面右侧眼窝和眼皮阴影", "eyes", True, "normal"),
    ("ClosedEye_R", "画面右侧普通闭眼线稿", "eyes", False, "closed_eye"),
    ("Mouth_ClosedLine", "闭嘴线", "mouth", True, "normal"),
    ("Mouth_UpperLip", "上嘴唇轮廓", "mouth", True, "normal"),
    ("Mouth_LowerLip", "下嘴唇轮廓", "mouth", True, "normal"),
    ("Mouth_Inner", "口腔内部", "mouth", False, "open"),
    ("Mouth_UpperTeeth", "上排牙齿", "mouth", False, "open"),
    ("Mouth_LowerTeeth", "下排牙齿", "mouth", False, "open"),
    ("Mouth_Tongue", "舌头", "mouth", False, "open"),
    ("Mouth_TongueShadow", "舌头阴影", "mouth", False, "open"),
    ("Mouth_SmileCorner_L", "画面左侧微笑嘴角", "mouth", True, "smile"),
    ("Mouth_SmileCorner_R", "画面右侧微笑嘴角", "mouth", True, "smile"),
    ("BackHair_Base", "完整后发大底", "hair_back", True, "normal"),
    ("BackHair_Center", "后发中央发束", "hair_back", True, "normal"),
    ("BackHair_L_Outer", "画面左侧后发外层", "hair_back", True, "normal"),
    ("BackHair_L_Middle", "画面左侧后发中层", "hair_back", True, "normal"),
    ("BackHair_L_Inner", "画面左侧后发内层", "hair_back", True, "normal"),
    ("BackHair_R_Outer", "画面右侧后发外层", "hair_back", True, "normal"),
    ("BackHair_R_Middle", "画面右侧后发中层", "hair_back", True, "normal"),
    ("BackHair_R_Inner", "画面右侧后发内层", "hair_back", True, "normal"),
    ("BackHair_L_LowerTip", "画面左侧后发下方发梢", "hair_back", True, "normal"),
    ("BackHair_R_LowerTip", "画面右侧后发下方发梢", "hair_back", True, "normal"),
    ("BackHair_Shadow_L", "画面左侧后发阴影", "hair_back", True, "normal"),
    ("BackHair_Shadow_R", "画面右侧后发阴影", "hair_back", True, "normal"),
    ("FrontHair_Crown", "头顶前发基础", "hair_front", True, "normal"),
    ("Bang_Center", "中央刘海", "hair_front", True, "normal"),
    ("Bang_L_Inner", "画面左侧内层刘海", "hair_front", True, "normal"),
    ("Bang_L_Outer", "画面左侧外层刘海", "hair_front", True, "normal"),
    ("Bang_R_Inner", "画面右侧内层刘海", "hair_front", True, "normal"),
    ("Bang_R_Outer", "画面右侧外层刘海", "hair_front", True, "normal"),
    ("TempleHair_L", "画面左侧鬓发", "hair_front", True, "normal"),
    ("TempleHair_R", "画面右侧鬓发", "hair_front", True, "normal"),
    ("SideLock_L_Front", "画面左侧前层侧发", "hair_front", True, "normal"),
    ("SideLock_L_Back", "画面左侧后层侧发", "hair_front", True, "normal"),
    ("SideLock_R_Front", "画面右侧前层侧发", "hair_front", True, "normal"),
    ("SideLock_R_Back", "画面右侧后层侧发", "hair_front", True, "normal"),
    ("LongSideHair_L", "画面左侧长发束", "hair_front", True, "normal"),
    ("LongSideHair_R", "画面右侧长发束", "hair_front", True, "normal"),
    ("Ahoge_Base", "呆毛根部", "hair_front", True, "normal"),
    ("Ahoge_Tip", "呆毛末端", "hair_front", True, "normal"),
    ("HairRibbon_L_Knot", "画面左侧发饰蝴蝶结结心", "ribbons", True, "normal"),
    ("HairRibbon_L_LoopUpper", "画面左侧蝴蝶结上环", "ribbons", True, "normal"),
    ("HairRibbon_L_LoopLower", "画面左侧蝴蝶结下环", "ribbons", True, "normal"),
    ("HairRibbon_L_TailFront", "画面左侧蝴蝶结前层尾带", "ribbons", True, "normal"),
    ("HairRibbon_L_TailBack", "画面左侧蝴蝶结后层尾带", "ribbons", True, "normal"),
    ("HairRibbon_R_Knot", "画面右侧发饰蝴蝶结结心", "ribbons", True, "normal"),
    ("HairRibbon_R_LoopUpper", "画面右侧蝴蝶结上环", "ribbons", True, "normal"),
    ("HairRibbon_R_LoopLower", "画面右侧蝴蝶结下环", "ribbons", True, "normal"),
    ("HairRibbon_R_TailFront", "画面右侧蝴蝶结前层尾带", "ribbons", True, "normal"),
    ("HairRibbon_R_TailBack", "画面右侧蝴蝶结后层尾带", "ribbons", True, "normal"),
    ("Torso_Underlay", "躯干遮挡补全底层", "clothes", True, "normal"),
    ("Jacket_Back", "制服后层", "clothes", True, "normal"),
    ("Jacket_Front_L", "制服画面左侧衣襟", "clothes", True, "normal"),
    ("Jacket_Front_R", "制服画面右侧衣襟", "clothes", True, "normal"),
    ("Jacket_CenterOverlap", "制服中央交叠部分", "clothes", True, "normal"),
    ("SailorCollar_Back", "水手领后层", "clothes", True, "normal"),
    ("SailorCollar_L", "水手领画面左侧", "clothes", True, "normal"),
    ("SailorCollar_R", "水手领画面右侧", "clothes", True, "normal"),
    ("NeckScarf", "领口领巾", "clothes", True, "normal"),
    ("Jacket_Piping_Center", "制服中央黄色装饰线", "clothes", True, "normal"),
    ("Jacket_Piping_Bottom", "制服底部黄色装饰线", "clothes", True, "normal"),
    ("Pocket_L", "画面左侧口袋和装饰边", "clothes", True, "normal"),
    ("Pocket_R", "画面右侧口袋和装饰边", "clothes", True, "normal"),
    ("Button_Upper_L", "画面左上制服纽扣", "clothes", True, "normal"),
    ("Button_Lower_L", "画面左下制服纽扣", "clothes", True, "normal"),
    ("Button_Upper_R", "画面右上制服纽扣", "clothes", True, "normal"),
    ("Button_Lower_R", "画面右下制服纽扣", "clothes", True, "normal"),
    ("ChestBow_Knot", "胸前蝴蝶结结心", "chest_bow", True, "normal"),
    ("ChestBow_L_Loop", "胸前蝴蝶结画面左侧环", "chest_bow", True, "normal"),
    ("ChestBow_R_Loop", "胸前蝴蝶结画面右侧环", "chest_bow", True, "normal"),
    ("ChestBow_L_Tail", "胸前蝴蝶结画面左侧尾带", "chest_bow", True, "normal"),
    ("ChestBow_R_Tail", "胸前蝴蝶结画面右侧尾带", "chest_bow", True, "normal"),
    ("ChestBow_Shadow", "胸前蝴蝶结阴影", "chest_bow", True, "normal"),
    ("Arm_L_ShoulderJoint", "画面左侧肩部连接补全层", "arms", True, "normal"),
    ("Sleeve_L_Upper", "画面左侧上臂衣袖", "arms", True, "normal"),
    ("Sleeve_L_Lower", "画面左侧前臂衣袖", "arms", True, "normal"),
    ("Cuff_L", "画面左侧袖口", "arms", True, "normal"),
    ("Hand_L_Base", "画面左侧手主体", "arms", True, "normal"),
    ("Hand_L_Fingers", "画面左侧手指线稿和细节", "arms", True, "normal"),
    ("Arm_R_ShoulderJoint", "画面右侧肩部连接补全层", "arms", True, "normal"),
    ("Sleeve_R_Upper", "画面右侧上臂衣袖", "arms", True, "normal"),
    ("Sleeve_R_Lower", "画面右侧前臂衣袖", "arms", True, "normal"),
    ("Cuff_R", "画面右侧袖口", "arms", True, "normal"),
    ("Hand_R_Base", "画面右侧手主体", "arms", True, "normal"),
    ("Hand_R_Fingers", "画面右侧手指线稿和细节", "arms", True, "normal"),
    ("Skirt_Back", "裙子后层", "skirt", True, "normal"),
    ("Skirt_Waist", "裙子腰部", "skirt", True, "normal"),
    ("Skirt_Base", "裙子完整基础底层", "skirt", True, "normal"),
    ("Pleat_L_Outer", "画面左侧最外裙褶", "skirt", True, "normal"),
    ("Pleat_L_Inner", "画面左侧内层裙褶", "skirt", True, "normal"),
    ("Pleat_Center_L", "中央偏画面左侧裙褶", "skirt", True, "normal"),
    ("Pleat_Center", "中央裙褶", "skirt", True, "normal"),
    ("Pleat_Center_R", "中央偏画面右侧裙褶", "skirt", True, "normal"),
    ("Pleat_R_Inner", "画面右侧内层裙褶", "skirt", True, "normal"),
    ("Pleat_R_Outer", "画面右侧最外裙褶", "skirt", True, "normal"),
    ("Skirt_Shadow", "裙子统一阴影层", "skirt", True, "normal"),
    ("Thigh_L", "画面左侧大腿皮肤", "legs", True, "normal"),
    ("Stocking_L", "画面左侧长袜和小腿", "legs", True, "normal"),
    ("Shoe_L", "画面左侧鞋主体", "legs", True, "normal"),
    ("ShoeStrap_L", "画面左侧鞋带", "legs", True, "normal"),
    ("ShoeHighlight_L", "画面左侧鞋高光", "legs", True, "normal"),
    ("Thigh_R", "画面右侧大腿皮肤", "legs", True, "normal"),
    ("Stocking_R", "画面右侧长袜和小腿", "legs", True, "normal"),
    ("Shoe_R", "画面右侧鞋主体", "legs", True, "normal"),
    ("ShoeStrap_R", "画面右侧鞋带", "legs", True, "normal"),
    ("ShoeHighlight_R", "画面右侧鞋高光", "legs", True, "normal"),
]

EXT_DEFS: list[tuple[str, str, str, bool, str]] = [
    ("Scalp_Underlay", "刘海和头发下方的简化头皮覆盖底层", "extensions", False, "underlay"),
    ("Face_UnderHair", "被刘海和侧发遮挡的面部皮肤补全层", "extensions", False, "underlay"),
    ("Jaw_Underlay", "嘴部和下巴变形所需的简化下颌底层", "extensions", False, "underlay"),
    ("Waist_Underlay", "上衣和裙腰连接处的简化腰部底层", "extensions", False, "underlay"),
    ("Hip_Underlay", "裙子与双腿连接所需的简化髋部底层", "extensions", False, "underlay"),
    ("Arm_L_ElbowJoint", "画面左侧肘部连接补全层", "extensions", False, "underlay"),
    ("Arm_R_ElbowJoint", "画面右侧肘部连接补全层", "extensions", False, "underlay"),
    ("Wrist_L_Underlay", "画面左侧手腕袖内补全层", "extensions", False, "underlay"),
    ("Wrist_R_Underlay", "画面右侧手腕袖内补全层", "extensions", False, "underlay"),
    ("Knee_L_Joint", "画面左侧膝部连接补全层", "extensions", False, "underlay"),
    ("Knee_R_Joint", "画面右侧膝部连接补全层", "extensions", False, "underlay"),
    ("Ankle_L_Joint", "画面左侧踝部连接补全层", "extensions", False, "underlay"),
    ("Ankle_R_Joint", "画面右侧踝部连接补全层", "extensions", False, "underlay"),
    ("Skirt_Inner", "裙摆活动时用于遮挡的无身体细节裙内底层", "extensions", False, "underlay"),
    ("ClosedEyeSmile_L", "画面左侧微笑闭眼替换层", "extensions", False, "closed_smile"),
    ("ClosedEyeSmile_R", "画面右侧微笑闭眼替换层", "extensions", False, "closed_smile"),
    ("Tear_L", "画面左侧眼泪替换层", "extensions", False, "tear"),
    ("Tear_R", "画面右侧眼泪替换层", "extensions", False, "tear"),
    ("SweatDrop", "汗滴表情替换层", "extensions", False, "sweat"),
    ("Mouth_SmileClosed", "闭嘴微笑替换层", "extensions", False, "smile"),
    ("Mouth_FrownClosed", "闭嘴委屈或不满替换层", "extensions", False, "frown"),
    ("Mouth_O_Small", "小型 O 嘴替换层", "extensions", False, "small_o"),
    ("Mouth_Grin", "露齿笑替换层", "extensions", False, "grin"),
    ("Hand_L_AltOpen", "画面左侧张开手替换层", "extensions", False, "open_hand"),
    ("Hand_R_AltOpen", "画面右侧张开手替换层", "extensions", False, "open_hand"),
    ("Hand_L_AltFist", "画面左侧握拳手替换层", "extensions", False, "fist"),
    ("Hand_R_AltFist", "画面右侧握拳手替换层", "extensions", False, "fist"),
]


@dataclass
class LayerSpec:
    layer_id: str
    chinese_name: str
    group: str
    parent: str
    z_order: int
    default_visible: bool
    expression_variant: str | None
    action_variant: str | None
    recommended_deformer: str
    recommended_parameters: list[str]


GROUP_ORDER = {
    "hair_back": 10,
    "extensions": 15,
    "legs": 20,
    "skirt": 30,
    "clothes": 40,
    "chest_bow": 50,
    "arms": 55,
    "face": 60,
    "hair_front": 70,
    "eyes": 80,
    "mouth": 90,
    "ribbons": 100,
}


CAT_DIR = {
    "face": "face",
    "eyes": "eyes",
    "mouth": "mouth",
    "hair_back": "hair",
    "hair_front": "hair",
    "ribbons": "ribbons",
    "clothes": "clothes",
    "chest_bow": "clothes",
    "arms": "arms",
    "skirt": "skirt",
    "legs": "legs",
    "extensions": "extensions",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def choose_output(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for index in range(1, 1000):
        candidate = root / f"AyachiNeneDeskPet_v{index:03d}"
        if not candidate.exists():
            return candidate
    raise RuntimeError("No free version directory under output root")


def font(size: int) -> ImageFont.ImageFont:
    candidates = [
        Path(r"C:\Windows\Fonts\msyh.ttc"),
        Path(r"C:\Windows\Fonts\simhei.ttf"),
        Path(r"C:\Windows\Fonts\arial.ttf"),
    ]
    for candidate in candidates:
        if candidate.exists():
            try:
                return ImageFont.truetype(str(candidate), size)
            except OSError:
                pass
    return ImageFont.load_default()


def bbox_dict(mask: Image.Image) -> tuple[int, int, int, int]:
    box = mask.getbbox()
    if not box:
        return (0, 0, 0, 0)
    return box


def mask_union(*masks: Image.Image) -> Image.Image:
    result = Image.new("L", CANVAS, 0)
    for mask in masks:
        result = ImageChops.lighter(result, mask)
    return result


def mask_intersect(a: Image.Image, b: Image.Image) -> Image.Image:
    return ImageChops.multiply(a, b)


def make_shape(
    rectangles: Iterable[tuple[int, int, int, int]] = (),
    ellipses: Iterable[tuple[int, int, int, int]] = (),
    polygons: Iterable[Iterable[tuple[int, int]]] = (),
    lines: Iterable[tuple[list[tuple[int, int]], int]] = (),
    antialias: bool = False,
) -> Image.Image:
    # 2x supersampling keeps anti-aliased edges without multiplying the
    # per-layer working memory by sixteen.
    scale = 2 if antialias else 1
    mask = Image.new("L", (CANVAS[0] * scale, CANVAS[1] * scale), 0)
    draw = ImageDraw.Draw(mask)

    def box(values: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
        return tuple(int(value * scale) for value in values)  # type: ignore[return-value]

    for rectangle in rectangles:
        draw.rectangle(box(rectangle), fill=255)
    for ellipse in ellipses:
        draw.ellipse(box(ellipse), fill=255)
    for polygon in polygons:
        draw.polygon([(int(x * scale), int(y * scale)) for x, y in polygon], fill=255)
    for points, width in lines:
        draw.line(
            [(int(x * scale), int(y * scale)) for x, y in points],
            fill=255,
            width=max(1, int(width * scale)),
            joint="curve",
        )
    if antialias:
        mask = mask.resize(CANVAS, Image.Resampling.LANCZOS)
    return mask


@lru_cache(maxsize=None)
def region(name: str) -> Image.Image:
    regions: dict[str, Image.Image] = {
        "face": make_shape(ellipses=[(392, 172, 690, 526)], antialias=True),
        "eye_l": make_shape(ellipses=[(414, 295, 520, 424)], antialias=True),
        "eye_r": make_shape(ellipses=[(558, 295, 666, 424)], antialias=True),
        "brow_l": make_shape(rectangles=[(414, 260, 522, 318)], antialias=True),
        "brow_r": make_shape(rectangles=[(556, 260, 668, 318)], antialias=True),
        "mouth": make_shape(ellipses=[(478, 417, 558, 496)], antialias=True),
        "neck": make_shape(rectangles=[(478, 432, 566, 552)], antialias=True),
        "head": make_shape(ellipses=[(235, 20, 790, 560)], antialias=True),
        "back_hair": make_shape(
            polygons=[
                [(245, 90), (420, 30), (610, 32), (780, 95), (820, 530), (910, 760),
                 (785, 920), (665, 790), (350, 790), (170, 700), (245, 520)],
            ],
            antialias=True,
        ),
        "front_hair": make_shape(
            polygons=[
                [(235, 35), (510, 20), (795, 80), (750, 390), (665, 470),
                 (585, 370), (515, 430), (450, 350), (370, 460), (280, 350)],
            ],
            antialias=True,
        ),
        "long_hair_l": make_shape(
            polygons=[[(260, 285), (410, 280), (400, 780), (300, 900), (172, 720)]],
            antialias=True,
        ),
        "long_hair_r": make_shape(
            polygons=[[(615, 285), (760, 285), (875, 730), (740, 900), (625, 780)]],
            antialias=True,
        ),
        "ribbon_l": make_shape(ellipses=[(180, 570, 330, 700)], rectangles=[(230, 625, 280, 690)], antialias=True),
        "ribbon_r": make_shape(ellipses=[(700, 570, 895, 700)], rectangles=[(770, 625, 820, 690)], antialias=True),
        "torso": make_shape(polygons=[[(330, 470), (690, 470), (735, 815), (300, 815)]], antialias=True),
        "arm_l": make_shape(polygons=[[(270, 490), (410, 475), (405, 820), (330, 900), (245, 800)]], antialias=True),
        "arm_r": make_shape(polygons=[[(615, 475), (755, 500), (790, 800), (700, 900), (625, 820)]], antialias=True),
        "hand_l": make_shape(ellipses=[(260, 780, 365, 910)], antialias=True),
        "hand_r": make_shape(ellipses=[(660, 780, 765, 910)], antialias=True),
        "chest_bow": make_shape(ellipses=[(425, 500, 610, 650)], antialias=True),
        "skirt": make_shape(polygons=[[(285, 730), (740, 730), (760, 950), (280, 950)]], antialias=True),
        "leg_l": make_shape(polygons=[[(378, 890), (515, 890), (520, 1390), (485, 1460), (395, 1410)]], antialias=True),
        "leg_r": make_shape(polygons=[[(510, 890), (660, 890), (650, 1410), (620, 1460), (520, 1390)]], antialias=True),
        "shoe_l": make_shape(ellipses=[(385, 1345, 530, 1470)], antialias=True),
        "shoe_r": make_shape(ellipses=[(500, 1345, 665, 1470)], antialias=True),
    }
    return regions.get(name, make_shape())


def classify_masks(image: Image.Image, alpha: Image.Image) -> dict[str, Image.Image]:
    masks = {name: Image.new("L", CANVAS, 0) for name in ("hair", "skin", "yellow", "purple", "navy", "gray", "pink", "dark", "light")}
    pixels = image.load()
    out = {name: mask.load() for name, mask in masks.items()}
    alpha_pixels = alpha.load()
    for y in range(CANVAS[1]):
        for x in range(CANVAS[0]):
            if alpha_pixels[x, y] < 8:
                continue
            r, g, b, _ = pixels[x, y]
            maximum = max(r, g, b)
            minimum = min(r, g, b)
            spread = maximum - minimum
            avg = (r + g + b) / 3
            if maximum > 160 and spread < 62:
                out["hair"][x, y] = 255
            if r > 168 and r > g * 1.04 and g > b * 1.03 and b > 65:
                out["skin"][x, y] = 255
            if r > 150 and g > 110 and b < 145 and r >= g * 0.9:
                out["yellow"][x, y] = 255
            if b > 70 and b > g * 1.15 and r > 35 and b > r * 0.95:
                out["purple"][x, y] = 255
            if b >= r and b >= g and maximum < 155:
                out["navy"][x, y] = 255
            if spread < 46 and 45 < avg < 215:
                out["gray"][x, y] = 255
            if r > 145 and b > 95 and g < 195 and r > g * 1.02:
                out["pink"][x, y] = 255
            if maximum < 105:
                out["dark"][x, y] = 255
            if maximum > 180:
                out["light"][x, y] = 255
    return masks


def sample_color(image: Image.Image, point: tuple[int, int], fallback: tuple[int, int, int]) -> tuple[int, int, int, int]:
    x, y = point
    crop = image.crop((max(0, x - 4), max(0, y - 4), min(CANVAS[0], x + 5), min(CANVAS[1], y + 5))).convert("RGB")
    values = []
    for r, g, b in crop.getdata():
        if max(r, g, b) > 15:
            values.append((r, g, b))
    if not values:
        return (*fallback, 255)
    return tuple(int(sum(value[i] for value in values) / len(values)) for i in range(3)) + (255,)  # type: ignore[return-value]


def build_specs() -> list[LayerSpec]:
    raw = BASE_DEFS + EXT_DEFS
    specs: list[LayerSpec] = []
    for index, (name, chinese, group, visible, variant) in enumerate(raw, start=1):
        # Only the neutral variant participates in the default composite.
        # Expression/action layers remain real assets, but are mutually
        # exclusive and hidden until a preview explicitly enables them.
        visible = bool(visible and variant == "normal")
        side = "L" if ("_L" in name or name.endswith("_L")) else "R" if ("_R" in name or name.endswith("_R")) else ""
        if group == "face":
            parent = "Root/Head/Face"
            deformer = "Warp_Head_Face"
            params = ["ParamAngleX", "ParamAngleY", "ParamAngleZ"]
        elif group == "eyes":
            parent = f"Root/Head/Eyes/{side or 'Shared'}"
            deformer = f"Warp_Eye_{side or 'Shared'}"
            params = [f"ParamEye{side}Open" if side else "ParamEyeOpen", "ParamEyeBallX", "ParamEyeBallY"]
        elif group == "mouth":
            parent = "Root/Head/Mouth"
            deformer = "Warp_Mouth"
            params = ["ParamMouthOpenY", "ParamMouthForm"]
        elif group.startswith("hair") or group == "ribbons":
            parent = f"Root/Head/Hair/{'Back' if group == 'hair_back' else 'Front' if group == 'hair_front' else 'Ribbons'}"
            deformer = f"Warp_Hair_{side or 'Center'}"
            params = ["ParamAngleX", "ParamAngleY", "ParamAngleZ", "ParamHairSway"]
        elif group in ("arms",):
            parent = f"Root/Body/Arms/{side or 'Shared'}"
            deformer = f"Warp_Arm_{side or 'Shared'}"
            params = [f"ParamArm{side}Angle", f"ParamArm{side}Bend", f"ParamHand{side}Pose"]
        elif group == "legs":
            parent = f"Root/Body/Legs/{side or 'Shared'}"
            deformer = f"Warp_Leg_{side or 'Shared'}"
            params = [f"ParamLeg{side}Angle", f"ParamLeg{side}Bend", f"ParamAnkle{side}"]
        elif group == "skirt":
            parent = "Root/Body/Skirt"
            deformer = "Warp_Skirt"
            params = ["ParamBodyAngleX", "ParamSkirtSway"]
        elif group == "chest_bow":
            parent = "Root/Body/ChestBow"
            deformer = "Warp_ChestBow"
            params = ["ParamBodyAngleX", "ParamChestBowSway"]
        elif group == "extensions":
            parent = "Root/Extensions"
            deformer = "Warp_Extension"
            params = ["ParamAngleX", "ParamAngleY", "ParamAngleZ"]
        else:
            parent = "Root/Body/Uniform"
            deformer = "Warp_Body"
            params = ["ParamBodyAngleX", "ParamBodyAngleY", "ParamBodyAngleZ"]
        expression = variant if variant not in ("normal", "underlay") else None
        action = variant if variant in ("underlay", "open_hand", "fist") else None
        specs.append(LayerSpec(name, chinese, group, parent, GROUP_ORDER[group] * 1000 + index, visible, expression, action, deformer, params))
    return sorted(specs, key=lambda item: item.z_order)


def side_of(name: str) -> str | None:
    if "_L_" in name or name.endswith("_L"):
        return "L"
    if "_R_" in name or name.endswith("_R"):
        return "R"
    return None


def specific_shape(name: str) -> Image.Image | None:
    """Return a narrow semantic mask for a component with a stable location.

    The source artwork is retained inside these masks.  These shapes are only
    geometry gates; they do not paint new visible pixels.  An explicitly empty
    mask is used for replacement/underlay layers so a hidden layer can never
    accidentally duplicate an unrelated visible region.
    """
    synthetic_only = {
        "Brow_L_Angry", "Brow_R_Angry", "Brow_L_Sad", "Brow_R_Sad",
        "ClosedEye_L", "ClosedEye_R", "Mouth_Inner", "Mouth_UpperTeeth",
        "Mouth_LowerTeeth", "Mouth_Tongue", "Mouth_TongueShadow",
        "Mouth_SmileCorner_L", "Mouth_SmileCorner_R",
        "Scalp_Underlay", "Face_UnderHair", "Jaw_Underlay", "Waist_Underlay",
        "Hip_Underlay", "Arm_L_ElbowJoint", "Arm_R_ElbowJoint",
        "Wrist_L_Underlay", "Wrist_R_Underlay", "Knee_L_Joint",
        "Knee_R_Joint", "Ankle_L_Joint", "Ankle_R_Joint", "Skirt_Inner",
        "ClosedEyeSmile_L", "ClosedEyeSmile_R", "Tear_L", "Tear_R",
        "SweatDrop", "Mouth_SmileClosed", "Mouth_FrownClosed",
        "Mouth_O_Small", "Mouth_Grin", "Hand_L_AltOpen", "Hand_R_AltOpen",
        "Hand_L_AltFist", "Hand_R_AltFist",
    }
    if name in synthetic_only:
        return make_shape()

    # Face and neck details.
    if name == "Ear_L":
        return make_shape(ellipses=[(330, 300, 430, 482)], antialias=True)
    if name == "Ear_R":
        return make_shape(ellipses=[(650, 300, 750, 482)], antialias=True)
    if name == "Ear_Inner_L":
        return make_shape(ellipses=[(350, 330, 414, 450)], antialias=True)
    if name == "Ear_Inner_R":
        return make_shape(ellipses=[(666, 330, 730, 450)], antialias=True)
    if name == "Neck_Shadow":
        return make_shape(ellipses=[(478, 470, 566, 555)], antialias=True)
    if name == "Nose":
        return make_shape(ellipses=[(514, 402, 530, 420)], antialias=True)
    if name == "Blush_L":
        return make_shape(ellipses=[(418, 405, 488, 452)], antialias=True)
    if name == "Blush_R":
        return make_shape(ellipses=[(556, 405, 626, 452)], antialias=True)

    # Brows and eyes.  The broad eye-white layer keeps the source pixels; the
    # remaining layers are small gates for iris, pupil, highlights and lines.
    eye = side_of(name) or "R"
    x = 462 if eye == "L" else 610
    if name in {"Brow_L_Normal", "Brow_R_Normal"}:
        return make_shape(lines=[([(x - 40, 286), (x, 276), (x + 38, 286)], 8)], antialias=True)
    if name in {"EyeWhite_L", "EyeWhite_R"}:
        return make_shape(ellipses=[(410, 300, 522, 430)] if eye == "L" else [(555, 300, 667, 430)], antialias=True)
    if name in {"Iris_L", "Iris_R"}:
        return make_shape(ellipses=[(426, 326, 500, 420)] if eye == "L" else [(573, 326, 647, 420)], antialias=True)
    if name in {"Pupil_L", "Pupil_R"}:
        return make_shape(ellipses=[(449, 344, 482, 405)] if eye == "L" else [(596, 344, 629, 405)], antialias=True)
    if name in {"IrisGradient_L", "IrisGradient_R"}:
        return make_shape(ellipses=[(431, 370, 496, 421)] if eye == "L" else [(578, 370, 643, 421)], antialias=True)
    if name in {"HighlightMain_L", "HighlightMain_R"}:
        return make_shape(ellipses=[(437, 341, 458, 365)] if eye == "L" else [(584, 341, 605, 365)], antialias=True)
    if name in {"HighlightSub_L", "HighlightSub_R"}:
        return make_shape(ellipses=[(476, 397, 491, 414)] if eye == "L" else [(621, 397, 636, 414)], antialias=True)
    if name in {"UpperLash_L", "UpperLash_R"}:
        return make_shape(lines=[([(x, 330), (x + (48 if eye == "L" else -48), 320), (x + (82 if eye == "L" else -82), 345)], 13)], antialias=True)
    if name in {"LowerLash_L", "LowerLash_R"}:
        return make_shape(lines=[([(x, 414), (x + (38 if eye == "L" else -38), 424)], 7)], antialias=True)
    if name in {"UpperEyelid_L", "UpperEyelid_R"}:
        return make_shape(polygons=[[(x - 52, 300), (x + 52, 300), (x + 42, 337), (x - 42, 342)]] if eye == "L" else [[(x - 52, 300), (x + 52, 300), (x + 42, 342), (x - 42, 337)]], antialias=True)
    if name in {"EyelidLine_L", "EyelidLine_R"}:
        return make_shape(lines=[([(x - 47, 333), (x, 313), (x + 48, 335)], 6)], antialias=True)
    if name in {"EyeShadow_L", "EyeShadow_R"}:
        return make_shape(ellipses=[(x - 58, 286, x + 58, 355)], antialias=True)

    # Mouth parts.  The source has a small neutral mouth, so the closed-line
    # layer owns the visible source region and alternate mouth assets are
    # generated only as explicit hidden replacements.
    if name == "Mouth_ClosedLine":
        return make_shape(ellipses=[(502, 414, 544, 451)], antialias=True)
    if name == "Mouth_UpperLip":
        return make_shape(lines=[([(505, 430), (523, 424), (541, 430)], 4)], antialias=True)
    if name == "Mouth_LowerLip":
        return make_shape(lines=[([(505, 436), (523, 443), (541, 436)], 4)], antialias=True)

    # Back hair is retained by the broad base; component masks are distinct
    # strips so they can later receive independent deformers.
    if name == "BackHair_Center":
        return make_shape(polygons=[[(468, 36), (565, 36), (610, 720), (520, 850), (430, 720)]], antialias=True)
    if name == "BackHair_L_Outer":
        return make_shape(polygons=[[(228, 315), (330, 260), (360, 720), (265, 890), (178, 735)]], antialias=True)
    if name == "BackHair_L_Middle":
        return make_shape(polygons=[[(300, 300), (400, 260), (420, 750), (335, 850), (275, 690)]], antialias=True)
    if name == "BackHair_L_Inner":
        return make_shape(polygons=[[(370, 290), (450, 250), (465, 710), (405, 790), (350, 610)]], antialias=True)
    if name == "BackHair_R_Outer":
        return make_shape(polygons=[[(694, 270), (795, 330), (850, 735), (770, 885), (675, 720)]], antialias=True)
    if name == "BackHair_R_Middle":
        return make_shape(polygons=[[(624, 270), (724, 300), (760, 730), (690, 850), (620, 690)]], antialias=True)
    if name == "BackHair_R_Inner":
        return make_shape(polygons=[[(575, 250), (650, 290), (675, 720), (620, 790), (565, 610)]], antialias=True)
    if name == "BackHair_L_LowerTip":
        return make_shape(polygons=[[(205, 650), (330, 720), (286, 900), (220, 840)]], antialias=True)
    if name == "BackHair_R_LowerTip":
        return make_shape(polygons=[[(700, 720), (835, 650), (850, 840), (785, 900)]], antialias=True)
    if name == "BackHair_Shadow_L":
        return make_shape(polygons=[[(335, 390), (382, 350), (405, 760), (365, 790)]], antialias=True)
    if name == "BackHair_Shadow_R":
        return make_shape(polygons=[[(642, 350), (690, 390), (660, 790), (620, 760)]], antialias=True)

    # Front hair and side locks.
    if name == "FrontHair_Crown":
        return make_shape(polygons=[[(260, 40), (505, 20), (790, 90), (735, 230), (300, 245)]], antialias=True)
    if name == "Bang_Center":
        return make_shape(polygons=[[(478, 90), (570, 105), (578, 395), (528, 438), (486, 342)]], antialias=True)
    if name == "Bang_L_Inner":
        return make_shape(polygons=[[(420, 105), (488, 92), (485, 360), (445, 430), (410, 300)]], antialias=True)
    if name == "Bang_L_Outer":
        return make_shape(polygons=[[(330, 115), (425, 80), (420, 330), (360, 440), (300, 330)]], antialias=True)
    if name == "Bang_R_Inner":
        return make_shape(polygons=[[(568, 105), (635, 130), (650, 350), (620, 430), (578, 385)]], antialias=True)
    if name == "Bang_R_Outer":
        return make_shape(polygons=[[(635, 135), (725, 175), (735, 335), (680, 450), (645, 350)]], antialias=True)
    if name == "TempleHair_L":
        return make_shape(polygons=[[(310, 250), (385, 280), (405, 500), (350, 570), (305, 445)]], antialias=True)
    if name == "TempleHair_R":
        return make_shape(polygons=[[(640, 280), (715, 250), (720, 445), (675, 570), (620, 500)]], antialias=True)
    if name == "SideLock_L_Front":
        return make_shape(polygons=[[(300, 365), (355, 390), (330, 685), (265, 770), (255, 610)]], antialias=True)
    if name == "SideLock_L_Back":
        return make_shape(polygons=[[(345, 395), (405, 420), (380, 735), (315, 830), (300, 665)]], antialias=True)
    if name == "SideLock_R_Front":
        return make_shape(polygons=[[(670, 390), (725, 365), (770, 610), (760, 770), (695, 685)]], antialias=True)
    if name == "SideLock_R_Back":
        return make_shape(polygons=[[(620, 420), (680, 395), (725, 665), (710, 830), (645, 735)]], antialias=True)
    if name == "Ahoge_Base":
        return make_shape(lines=[([(500, 95), (475, 55), (445, 35)], 12)], antialias=True)
    if name == "Ahoge_Tip":
        return make_shape(lines=[([(445, 35), (405, 27), (372, 45)], 12)], antialias=True)

    # Hair ribbons: each sub-piece has its own gate around the visible bow.
    left = name.startswith("HairRibbon_L")
    if name.startswith("HairRibbon_"):
        cx = 250 if left else 820
        if name.endswith("_Knot"):
            return make_shape(ellipses=[(cx - 23, 612, cx + 23, 655)], antialias=True)
        if name.endswith("_LoopUpper"):
            return make_shape(ellipses=[(cx - 75, 588, cx - 5, 638)] if left else [(cx + 5, 588, cx + 75, 638)], antialias=True)
        if name.endswith("_LoopLower"):
            return make_shape(ellipses=[(cx - 70, 635, cx - 8, 690)] if left else [(cx + 8, 635, cx + 70, 690)], antialias=True)
        if name.endswith("_TailFront"):
            return make_shape(polygons=[[(cx - 10, 645), (cx + (75 if left else -75), 690), (cx + (45 if left else -45), 760), (cx - 14, 675)]], antialias=True)
        return make_shape(polygons=[[(cx + 8, 640), (cx + (-80 if left else 80), 705), (cx + (-45 if left else 45), 780), (cx + 18, 675)]], antialias=True)

    # Uniform and chest bow details.
    if name == "Jacket_Front_L":
        return make_shape(polygons=[[(320, 470), (520, 470), (520, 810), (300, 810)]], antialias=True)
    if name == "Jacket_Front_R":
        return make_shape(polygons=[[(520, 470), (705, 485), (735, 810), (520, 810)]], antialias=True)
    if name == "Jacket_CenterOverlap":
        return make_shape(rectangles=[(502, 470, 538, 815)], antialias=True)
    if name == "SailorCollar_Back":
        return make_shape(polygons=[[(420, 470), (610, 470), (650, 535), (380, 535)]], antialias=True)
    if name == "SailorCollar_L":
        return make_shape(polygons=[[(380, 480), (520, 480), (490, 545), (415, 530)]], antialias=True)
    if name == "SailorCollar_R":
        return make_shape(polygons=[[(520, 480), (655, 480), (620, 530), (550, 545)]], antialias=True)
    if name == "NeckScarf":
        return make_shape(ellipses=[(475, 495, 565, 575)], antialias=True)
    if name == "Jacket_Piping_Center":
        return make_shape(rectangles=[(500, 535, 535, 790)], antialias=True)
    if name == "Jacket_Piping_Bottom":
        return make_shape(rectangles=[(315, 765, 720, 810)], antialias=True)
    if name in {"Pocket_L", "Pocket_R"}:
        return make_shape(rectangles=[(345, 680, 430, 740)] if side_of(name) == "L" else [(610, 680, 695, 740)], antialias=True)
    button_boxes = {
        "Button_Upper_L": (455, 585, 485, 615), "Button_Lower_L": (455, 665, 485, 695),
        "Button_Upper_R": (555, 585, 585, 615), "Button_Lower_R": (555, 665, 585, 695),
    }
    if name in button_boxes:
        return make_shape(ellipses=[button_boxes[name]], antialias=True)
    bow_center = {"ChestBow_Knot": (520, 555, 565, 600), "ChestBow_L_Loop": (445, 520, 530, 590), "ChestBow_R_Loop": (510, 520, 595, 590), "ChestBow_L_Tail": (450, 570, 520, 680), "ChestBow_R_Tail": (520, 570, 590, 680)}
    if name in bow_center:
        return make_shape(ellipses=[bow_center[name]], antialias=True)
    if name == "ChestBow_Shadow":
        return make_shape(ellipses=[(470, 565, 570, 610)], antialias=True)

    # Arms and hands are separated into shoulder, sleeve, cuff, palm and
    # fingers while preserving the full sleeve/hand in their broad base.
    if name in {"Arm_L_ShoulderJoint", "Arm_R_ShoulderJoint"}:
        return make_shape(ellipses=[(300, 465, 410, 570)] if side_of(name) == "L" else [(615, 465, 725, 570)], antialias=True)
    if name in {"Sleeve_L_Upper", "Sleeve_R_Upper"}:
        return make_shape(polygons=[[(270, 500), (405, 500), (400, 670), (285, 700)]] if side_of(name) == "L" else [[(620, 500), (755, 500), (740, 700), (625, 670)]], antialias=True)
    if name in {"Sleeve_L_Lower", "Sleeve_R_Lower"}:
        return make_shape(polygons=[[(275, 650), (400, 630), (385, 805), (300, 825)]] if side_of(name) == "L" else [[(635, 630), (750, 650), (725, 825), (640, 805)]], antialias=True)
    if name in {"Cuff_L", "Cuff_R"}:
        return make_shape(rectangles=[(285, 780, 385, 835)] if side_of(name) == "L" else [(640, 780, 740, 835)], antialias=True)
    if name in {"Hand_L_Base", "Hand_R_Base"}:
        return make_shape(ellipses=[(260, 805, 365, 920)] if side_of(name) == "L" else [(660, 805, 765, 920)], antialias=True)
    if name in {"Hand_L_Fingers", "Hand_R_Fingers"}:
        return make_shape(lines=[([(300, 850), (290, 885), (300, 900), (312, 885)], 5)] if side_of(name) == "L" else [([(700, 850), (710, 885), (700, 900), (688, 885)], 5)], antialias=True)

    # Skirt base and independent pleat bands/shadow.
    if name == "Skirt_Back":
        return make_shape(polygons=[[(285, 730), (740, 730), (725, 825), (300, 825)]], antialias=True)
    if name == "Skirt_Base":
        return make_shape(polygons=[[(285, 730), (740, 730), (760, 950), (280, 950)]], antialias=True)
    if name == "Skirt_Waist":
        return make_shape(rectangles=[(310, 755, 725, 815)], antialias=True)
    pleat_shapes = {
        "Pleat_L_Outer": (290, 750, 365, 955), "Pleat_L_Inner": (350, 750, 425, 955),
        "Pleat_Center_L": (405, 750, 480, 955), "Pleat_Center": (465, 750, 545, 955),
        "Pleat_Center_R": (530, 750, 605, 955), "Pleat_R_Inner": (590, 750, 665, 955),
        "Pleat_R_Outer": (650, 750, 745, 955),
    }
    if name in pleat_shapes:
        x1, y1, x2, y2 = pleat_shapes[name]
        return make_shape(polygons=[[(x1, y1), (x2, y1), (x2 - 12, y2), (x1 + 12, y2)]], antialias=True)
    if name == "Skirt_Shadow":
        return make_shape(polygons=[[(300, 850), (735, 850), (720, 955), (315, 955)]], antialias=True)

    # Legs and footwear.
    if name in {"Thigh_L", "Thigh_R"}:
        return make_shape(polygons=[[(385, 895), (515, 895), (510, 1010), (395, 1010)]] if side_of(name) == "L" else [[(510, 895), (650, 895), (640, 1010), (515, 1010)]], antialias=True)
    if name in {"Stocking_L", "Stocking_R"}:
        return make_shape(polygons=[[(395, 975), (510, 975), (520, 1370), (485, 1410), (405, 1380)]] if side_of(name) == "L" else [[(515, 975), (640, 975), (630, 1380), (550, 1410), (515, 1370)]], antialias=True)
    if name in {"Shoe_L", "Shoe_R"}:
        return make_shape(ellipses=[(390, 1330, 530, 1470)] if side_of(name) == "L" else [(505, 1330, 665, 1470)], antialias=True)
    if name in {"ShoeStrap_L", "ShoeStrap_R"}:
        return make_shape(rectangles=[(410, 1335, 510, 1380)] if side_of(name) == "L" else [(525, 1335, 635, 1380)], antialias=True)
    if name in {"ShoeHighlight_L", "ShoeHighlight_R"}:
        return make_shape(ellipses=[(450, 1410, 485, 1440)] if side_of(name) == "L" else [(565, 1410, 600, 1440)], antialias=True)
    return None


def layer_region(name: str) -> tuple[str, Image.Image | None]:
    exact = specific_shape(name)
    if exact is not None:
        return "custom", exact
    if name.startswith(("EyeWhite", "Iris", "Pupil", "Highlight", "UpperLash", "LowerLash", "UpperEyelid", "EyelidLine", "EyeShadow", "ClosedEye")):
        return ("eye_l" if name.endswith("_L") else "eye_r"), None
    if name.startswith("Brow_"):
        return ("brow_l" if "_L_" in name else "brow_r"), None
    if name.startswith(("Mouth", "Nose", "Blush")):
        if name.startswith("Nose"):
            return "mouth", None
        if name.startswith("Blush"):
            return ("face", make_shape(ellipses=[(420, 400, 485, 455)] if name.endswith("_L") else [(575, 400, 640, 455)], antialias=True))
        return "mouth", None
    if name in ("Head_Base", "Face_Shadow"):
        return "face", None
    if name.startswith("Ear"):
        return ("face", make_shape(ellipses=[(354, 330, 432, 480)] if name.endswith("_L") else [(650, 330, 728, 480)], antialias=True))
    if name.startswith("Neck"):
        return "neck", None
    if name.startswith("BackHair"):
        if "_L_" in name or name.endswith("_L"):
            return "long_hair_l", None
        if "_R_" in name or name.endswith("_R"):
            return "long_hair_r", None
        return "back_hair", None
    if name.startswith(("FrontHair", "Bang", "TempleHair", "SideLock", "Ahoge")):
        if "_L_" in name or name.endswith("_L"):
            return "long_hair_l", None
        if "_R_" in name or name.endswith("_R"):
            return "long_hair_r", None
        return "front_hair", None
    if name.startswith("LongSideHair_L"):
        return "long_hair_l", None
    if name.startswith("LongSideHair_R"):
        return "long_hair_r", None
    if name.startswith("HairRibbon_L"):
        return "ribbon_l", None
    if name.startswith("HairRibbon_R"):
        return "ribbon_r", None
    if name.startswith(("Arm_L", "Sleeve_L", "Cuff_L", "Hand_L")):
        return "arm_l" if not name.startswith("Hand_L") else "hand_l", None
    if name.startswith(("Arm_R", "Sleeve_R", "Cuff_R", "Hand_R")):
        return "arm_r" if not name.startswith("Hand_R") else "hand_r", None
    if name.startswith("ChestBow"):
        return "chest_bow", None
    if name.startswith("Skirt") or name.startswith("Pleat"):
        return "skirt", None
    if name.startswith(("Thigh_L", "Stocking_L")):
        return "leg_l", None
    if name.startswith(("Thigh_R", "Stocking_R")):
        return "leg_r", None
    if name.startswith("Shoe_L"):
        return "shoe_l", None
    if name.startswith("Shoe_R"):
        return "shoe_r", None
    return "torso", None


def synthetic_shape(name: str) -> Image.Image:
    if name in ("Brow_L_Angry", "Brow_R_Angry"):
        left = side_of(name) == "L"
        x = 462 if left else 610
        return make_shape(lines=[([(x - 40, 292), (x, 270), (x + 38, 282)], 8)], antialias=True)
    if name in ("Brow_L_Sad", "Brow_R_Sad"):
        left = side_of(name) == "L"
        x = 462 if left else 610
        return make_shape(lines=[([(x - 40, 270), (x, 292), (x + 38, 282)], 8)], antialias=True)
    if name == "Scalp_Underlay":
        return make_shape(ellipses=[(280, 55, 750, 315)], antialias=True)
    if name == "Face_UnderHair":
        return make_shape(polygons=[[(315, 225), (710, 225), (690, 470), (625, 520), (400, 520), (330, 470)]], antialias=True)
    if name == "Jaw_Underlay":
        return make_shape(ellipses=[(420, 355, 665, 530)], antialias=True)
    if name == "Torso_Underlay":
        return make_shape(polygons=[[(330, 470), (690, 470), (715, 820), (315, 820)]], antialias=True)
    if name == "Waist_Underlay":
        return make_shape(rectangles=[(335, 745, 690, 850)], antialias=True)
    if name == "Hip_Underlay":
        return make_shape(ellipses=[(330, 820, 700, 1000)], antialias=True)
    if name.startswith("Arm_L_Elbow"):
        return make_shape(ellipses=[(290, 650, 410, 790)], antialias=True)
    if name.startswith("Arm_R_Elbow"):
        return make_shape(ellipses=[(615, 650, 735, 790)], antialias=True)
    if name.startswith("Wrist_L"):
        return make_shape(ellipses=[(285, 785, 370, 875)], antialias=True)
    if name.startswith("Wrist_R"):
        return make_shape(ellipses=[(655, 785, 740, 875)], antialias=True)
    if name.startswith("Knee_L"):
        return make_shape(ellipses=[(390, 1040, 510, 1160)], antialias=True)
    if name.startswith("Knee_R"):
        return make_shape(ellipses=[(510, 1040, 640, 1160)], antialias=True)
    if name.startswith("Ankle_L"):
        return make_shape(ellipses=[(390, 1280, 510, 1415)], antialias=True)
    if name.startswith("Ankle_R"):
        return make_shape(ellipses=[(515, 1280, 650, 1415)], antialias=True)
    if name == "Skirt_Inner":
        return make_shape(polygons=[[(290, 750), (735, 750), (770, 950), (270, 950)]], antialias=True)
    if name.startswith("ClosedEyeSmile"):
        left = side_of(name) == "L"
        x = 462 if left else 606
        return make_shape(lines=[([(x - 35, 365), (x, 378), (x + 35, 365)], 7)], antialias=True)
    if name.startswith("ClosedEye"):
        left = side_of(name) == "L"
        x = 462 if left else 606
        return make_shape(lines=[([(x - 35, 370), (x, 378), (x + 35, 370)], 7)], antialias=True)
    if name.startswith("Tear"):
        left = side_of(name) == "L"
        x = 475 if left else 620
        return make_shape(ellipses=[(x - 9, 390, x + 9, 430)], polygons=[[(x, 425), (x - 13, 445), (x + 13, 445)]], antialias=True)
    if name == "SweatDrop":
        return make_shape(ellipses=[(690, 230, 725, 290)], polygons=[[(708, 270), (685, 305), (730, 305)]], antialias=True)
    if name == "Mouth_Inner":
        return make_shape(ellipses=[(497, 415, 549, 467)], antialias=True)
    if name in ("Mouth_UpperTeeth", "Mouth_LowerTeeth"):
        return make_shape(rectangles=[(501, 420, 545, 435)] if name.endswith("UpperTeeth") else [(503, 445, 543, 460)], antialias=True)
    if name == "Mouth_Tongue":
        return make_shape(ellipses=[(500, 440, 546, 466)], antialias=True)
    if name == "Mouth_TongueShadow":
        return make_shape(ellipses=[(510, 452, 538, 466)], antialias=True)
    if name == "Mouth_SmileCorner_L":
        return make_shape(lines=[([(501, 435), (492, 430)], 5)], antialias=True)
    if name == "Mouth_SmileCorner_R":
        return make_shape(lines=[([(545, 435), (554, 430)], 5)], antialias=True)
    if name == "Mouth_SmileClosed":
        return make_shape(lines=[([(485, 457), (520, 470), (555, 457)], 6)], antialias=True)
    if name == "Mouth_FrownClosed":
        return make_shape(lines=[([(485, 470), (520, 457), (555, 470)], 6)], antialias=True)
    if name == "Mouth_O_Small":
        return make_shape(ellipses=[(505, 445, 540, 480)], antialias=True)
    if name == "Mouth_Grin":
        return make_shape(ellipses=[(478, 445, 560, 485)], antialias=True)
    if name.endswith("AltOpen"):
        if side_of(name) == "L":
            return make_shape(ellipses=[(255, 785, 375, 925)], lines=[([(275, 815), (245, 770)], 6), ([(295, 810), (280, 755)], 6), ([(315, 810), (320, 755)], 6), ([(335, 815), (360, 775)], 6)], antialias=True)
        return make_shape(ellipses=[(650, 785, 770, 925)], lines=[([(750, 815), (780, 770)], 6), ([(730, 810), (745, 755)], 6), ([(710, 810), (705, 755)], 6), ([(690, 815), (665, 775)], 6)], antialias=True)
    if name.endswith("AltFist"):
        return make_shape(ellipses=[(270, 805, 360, 900)] if side_of(name) == "L" else [(660, 805, 750, 900)], antialias=True)
    return make_shape()


def fill_color(name: str, source: Image.Image) -> tuple[int, int, int, int]:
    if "Hair" in name or "Scalp" in name or "Ahoge" in name:
        return sample_color(source, (510, 120), (226, 224, 231))
    if "Face" in name or "Jaw" in name or "Ear" in name or "Neck" in name or "Hand" in name or "Thigh" in name or "Wrist" in name:
        return sample_color(source, (520, 270), (255, 218, 194))
    if "Bow" in name or "Ribbon" in name or "Piping" in name or "Button" in name:
        return sample_color(source, (520, 560), (244, 196, 57))
    if "Mouth" in name or "Tongue" in name:
        return (108, 42, 63, 255) if "Inner" in name or "Tongue" in name or "Grin" in name else (74, 38, 58, 255)
    if "Tear" in name or "Sweat" in name:
        return (111, 207, 245, 230)
    if "Eye" in name or "Iris" in name or "Pupil" in name or "Lash" in name or "Brow" in name:
        return (68, 40, 70, 255)
    if "Skirt" in name or "Pleat" in name:
        return sample_color(source, (515, 820), (157, 160, 175))
    if "Stocking" in name:
        return sample_color(source, (455, 1120), (86, 81, 91))
    if "Shoe" in name or "Ankle" in name:
        return sample_color(source, (455, 1400), (65, 58, 70))
    return sample_color(source, (515, 620), (44, 47, 68))


def apply_alpha(image: Image.Image, mask: Image.Image) -> Image.Image:
    result = image.copy().convert("RGBA")
    result.putalpha(mask)
    return result


def create_master(source: Image.Image) -> tuple[Image.Image, Image.Image]:
    source = source.convert("RGBA")
    alpha = source.getchannel("A")
    # Keep anti-aliased character edges while removing the 0-7 alpha ambient
    # halo visible in the source corners.
    strong = alpha.point(lambda value: 255 if value >= 64 else 0)
    support = strong.filter(ImageFilter.MaxFilter(25))
    keep = ImageChops.multiply(alpha, support)
    keep = keep.point(lambda value: value if value >= 4 else 0)
    master = source.copy()
    master.putalpha(keep)
    return master, keep


def layer_masks(spec: LayerSpec, source: Image.Image, alpha: Image.Image, classes: dict[str, Image.Image]) -> tuple[Image.Image, Image.Image, str, bool]:
    name = spec.layer_id
    region_name, custom = layer_region(name)
    is_custom = custom is not None
    shape = custom if custom is not None else region(region_name)
    visible = mask_intersect(alpha, shape)
    synthetic = synthetic_shape(name)
    fill = Image.new("L", CANVAS, 0)

    # Refine small semantic components by their expected color/position, but
    # retain the geometry fallback so a source antialias edge is not lost.
    color_key: str | None = None
    if "Ribbon" in name:
        color_key = "pink"
    elif "ChestBow" in name or "Piping" in name or "Button" in name:
        color_key = "yellow"
    elif name.startswith(("Iris", "Pupil")):
        color_key = "purple"
    elif name.startswith("Highlight"):
        color_key = "light"
    elif name.startswith("BackHair") or name.startswith(("FrontHair", "Bang", "TempleHair", "SideLock", "LongSideHair", "Ahoge")):
        color_key = "hair"
    elif name.startswith("Brow") or name.startswith(("UpperLash", "LowerLash", "EyelidLine")):
        color_key = "dark"
    elif name.startswith(("Thigh", "Hand", "Wrist", "Ear", "Neck")):
        color_key = "skin"
    elif name.startswith("Stocking"):
        color_key = "gray"

    refine_custom = name in {
        "Hand_L_Base", "Hand_R_Base",
    }
    if color_key and (not is_custom or refine_custom):
        refined = mask_intersect(visible, classes[color_key])
        if refined.getbbox():
            visible = refined

    # The broad Head_Base keeps the full source face as an underpainting.
    # Independent eye, brow and mouth layers are composited above it; retaining
    # the base pixels prevents reconstruction gaps when a fine feature is hidden.
    if name == "Face_Shadow":
        visible = mask_intersect(visible, make_shape(ellipses=[(390, 330, 695, 530)], antialias=True))

    if synthetic.getbbox():
        fill = synthetic

    # A few visible-only layer masks are deliberately narrow; their hidden
    # support is generated by the safe synthetic shape above.
    final_mask = mask_union(visible, fill)
    # A replacement/underlay layer is inferred even when its candidate shape
    # is empty; it must remain review_required rather than looking complete.
    inferred = bool(fill.getbbox()) or spec.group == "extensions" or (spec.expression_variant not in (None, "normal"))
    return visible, fill, region_name, inferred


def make_layer_image(source: Image.Image, visible: Image.Image, fill: Image.Image, name: str) -> Image.Image:
    layer = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
    color = fill_color(name, source)
    if fill.getbbox():
        fill_rgba = Image.new("RGBA", CANVAS, color)
        fill_rgba.putalpha(fill)
        layer.alpha_composite(fill_rgba)
    visible_rgba = source.copy().convert("RGBA")
    visible_rgba.putalpha(visible)
    layer.alpha_composite(visible_rgba)
    return layer


def save_reference_images(root: Path, source_path_input: Path, source: Image.Image, master: Image.Image, alpha: Image.Image, specs: list[LayerSpec], visible_masks: dict[str, Image.Image], colors: dict[str, tuple[int, int, int, int]]) -> None:
    reference = root / "00_reference"
    reference.mkdir(parents=True, exist_ok=True)
    source_path = reference / "source.png"
    source_path.unlink(missing_ok=True)
    # The source copy is byte preserving and its hash is checked by the caller.
    shutil.copy2(source_path_input, source_path)
    master.save(reference / "master_cutout.png")

    color_ref = Image.new("RGBA", CANVAS, (20, 20, 28, 255))
    faded = master.copy()
    faded.putalpha(faded.getchannel("A").point(lambda value: min(120, value)))
    color_ref.alpha_composite(faded)
    draw = ImageDraw.Draw(color_ref)
    swatches = [
        ("hair", colors["hair"], (40, 80)),
        ("skin", colors["skin"], (40, 150)),
        ("eye", colors["eye"], (40, 220)),
        ("uniform", colors["uniform"], (40, 290)),
        ("yellow", colors["yellow"], (40, 360)),
        ("skirt", colors["skirt"], (40, 430)),
        ("stocking", colors["stocking"], (40, 500)),
        ("shoe", colors["shoe"], (40, 570)),
    ]
    for label, color, point in swatches:
        draw.rectangle((point[0], point[1], point[0] + 44, point[1] + 44), fill=color)
        draw.text((point[0] + 54, point[1] + 12), label, fill=(255, 255, 255, 255), font=font(18))
    color_ref.save(reference / "color_reference.png")

    anchors = {
        "head_center": (512, 275), "chin_center": (520, 490),
        "eye_L_center": (466, 360), "eye_R_center": (610, 360),
        "eye_L_corner": (425, 365), "eye_R_corner": (650, 365),
        "brow_L_center": (465, 285), "brow_R_center": (610, 285),
        "nose_tip": (520, 430), "mouth_center": (520, 462),
        "neck_center": (520, 500), "shoulder_L": (355, 500), "shoulder_R": (675, 500),
        "elbow_L": (300, 700), "elbow_R": (710, 700),
        "wrist_L": (315, 825), "wrist_R": (705, 825),
        "hand_L_center": (315, 855), "hand_R_center": (705, 855),
        "waist_center": (520, 760), "hip_center": (520, 860),
        "knee_L": (450, 1090), "knee_R": (575, 1090),
        "ankle_L": (450, 1370), "ankle_R": (575, 1370),
        "shoe_L_center": (455, 1420), "shoe_R_center": (580, 1420),
    }
    anchor_img = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
    dark = master.copy()
    dark.putalpha(dark.getchannel("A").point(lambda value: min(80, value)))
    anchor_img.alpha_composite(dark)
    draw = ImageDraw.Draw(anchor_img)
    for label, (x, y) in anchors.items():
        draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=(255, 50, 100, 255))
        draw.text((x + 8, y - 8), label, fill=(255, 255, 255, 255), font=font(12))
    anchor_img.save(reference / "anchor_reference.png")

    visible_ref = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
    colors_by_group = {
        "face": (255, 120, 120, 100), "eyes": (120, 180, 255, 100), "mouth": (255, 100, 220, 100),
        "hair_back": (170, 170, 255, 100), "hair_front": (100, 230, 255, 100), "ribbons": (255, 180, 120, 100),
        "clothes": (100, 255, 160, 100), "chest_bow": (255, 230, 80, 100), "arms": (190, 130, 255, 100),
        "skirt": (140, 255, 220, 100), "legs": (230, 230, 230, 100), "extensions": (255, 255, 80, 90),
    }
    group_masks: dict[str, Image.Image] = {}
    for spec in specs:
        group_masks[spec.group] = mask_union(
            group_masks.get(spec.group, Image.new("L", CANVAS, 0)),
            visible_masks[spec.layer_id],
        )
    for group, mask in group_masks.items():
        tint_color = colors_by_group[group]
        tint = Image.new("RGBA", CANVAS, tint_color)
        tint.putalpha(mask.point(lambda value: int(value * tint_color[3] / 255)))
        visible_ref.alpha_composite(tint)
    visible_ref.save(reference / "visible_region_reference.png")

    occ = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
    draw = ImageDraw.Draw(occ)
    relations = [
        ("bangs_over_face", (300, 100, 730, 430), (255, 100, 100, 150)),
        ("hair_over_ears", (280, 300, 750, 510), (100, 150, 255, 150)),
        ("jacket_over_torso", (300, 470, 735, 815), (100, 255, 150, 150)),
        ("skirt_over_hip", (280, 735, 750, 950), (255, 210, 80, 150)),
        ("stocking_under_skirt", (375, 880, 665, 1000), (230, 230, 230, 150)),
        ("shoe_over_stocking", (380, 1330, 670, 1470), (220, 120, 255, 150)),
    ]
    for label, box, color in relations:
        draw.rectangle(box, outline=color, width=4)
        draw.text((box[0] + 6, box[1] + 6), label, fill=color, font=font(16))
    occ.save(reference / "occlusion_map.png")

    edges = ImageOps.grayscale(source).filter(ImageFilter.FIND_EDGES)
    edges = ImageOps.autocontrast(edges)
    lineart = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
    lineart.putalpha(edges.point(lambda value: min(255, value * 2)))
    lineart.paste((25, 20, 35, 255), (0, 0, CANVAS[0], CANVAS[1]), lineart.getchannel("A"))
    lineart.save(reference / "lineart_reference.png")
    (reference / "anchors.json").write_text(json.dumps(anchors, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def category_overview(root: Path, items: list[tuple[str, Image.Image]], filename: str, mode: str) -> None:
    cell_w, cell_h = 256, 384
    columns = 4
    rows = max(1, math.ceil(len(items) / columns))
    canvas = Image.new("RGBA", (columns * cell_w, rows * cell_h), (32, 32, 40, 255))
    draw = ImageDraw.Draw(canvas)
    for index, (name, image) in enumerate(items):
        x = (index % columns) * cell_w
        y = (index // columns) * cell_h
        box = image.getbbox()
        if not box:
            continue
        cropped = image.crop(box)
        if mode == "mask":
            thumbnail = Image.new("RGBA", cropped.size, (0, 0, 0, 255))
            white = Image.new("RGBA", cropped.size, (255, 255, 255, 255))
            thumbnail.paste(white, (0, 0), cropped)
        else:
            thumbnail = cropped.convert("RGBA")
        thumb = ImageOps.contain(thumbnail, (cell_w - 8, cell_h - 32), Image.Resampling.LANCZOS)
        canvas.alpha_composite(thumb, (x + (cell_w - thumb.width) // 2, y + 4))
        draw.text((x + 4, y + cell_h - 24), name[:32], fill=(255, 255, 255, 255), font=font(12))
    canvas.save(root / filename)


def make_docs(root: Path, specs: list[LayerSpec], requested_path: Path, actual_path: Path, source_hash: str) -> None:
    docs = root / "01_documents"
    docs.mkdir(parents=True, exist_ok=True)
    names = "\n".join(f"{i + 1}. `{spec.layer_id}` — {spec.chinese_name}" for i, spec in enumerate(specs))
    (docs / "需求与拆分方案.md").write_text(
        f"# AyachiNene Live2D 分层原画素材包\n\n"
        f"输入 SHA-256：`{source_hash}`\n\n"
        f"实际输出目录：`{actual_path}`\n\n"
        f"请求输出目录：`{requested_path}`（本次按工作区方案暂不写入）\n\n"
        "本包以单一人物母图为像素来源，先审核轮廓，再写入彩色 Alpha；隐藏区域是基于可见结构的合理推断，不代表官方隐藏设计。\n\n"
        "## 左右规则\n\nL/R 始终表示观看者看到的画面左侧/右侧。文档和元数据禁止使用角色自身左右表述。\n\n"
        "## 图层清单\n\n" + names + "\n",
        encoding="utf-8",
    )
    (docs / "中英图层名称对照表.md").write_text("# 中英图层名称对照表\n\n" + names + "\n", encoding="utf-8")
    (docs / "遮挡关系.md").write_text(
        "# 遮挡关系\n\n"
        "- 前发、刘海和侧发覆盖头部皮肤、耳朵和眼皮连接区域。\n"
        "- 制服和袖子覆盖躯干及肩肘连接补全层。\n"
        "- 裙子覆盖髋部与大腿连接区域。\n"
        "- 长袜覆盖小腿，鞋体覆盖袜口与踝部连接。\n"
        "- 所有底层只使用简化封闭形状，不包含裸体、内衣或敏感细节。\n",
        encoding="utf-8",
    )
    (docs / "图层顺序.md").write_text(
        "# 图层顺序\n\n"
        "PSD 使用 `z_order.json` 的数值从后向前排列；扩展替换层默认隐藏，互斥层不会在默认合成中同时显示。\n",
        encoding="utf-8",
    )
    (docs / "补画区域说明.md").write_text(
        "# 补画区域说明\n\n"
        "每层的隐藏补画描述、遮挡方、重叠余量、置信度和复核状态均记录在 `manifest.json`。低置信度或合成检查不通过的层标记为 `review_required`。\n",
        encoding="utf-8",
    )
    (docs / "Cubism绑定建议.md").write_text(
        "# Cubism 绑定建议\n\n"
        "本文件只提供父级、变形器和参数建议，不包含 ArtMesh、变形器正式绑定、物理演算、动作文件或 moc3。建议先导入并检查 PSD 的层级与遮挡，再制作网格。\n\n"
        "建议参数包括 `ParamAngleX/Y/Z`、眼睛开合、眼球 X/Y、`ParamMouthOpenY`、`ParamMouthForm`、身体角度、手臂弯曲、腿部弯曲和头发摆动。\n",
        encoding="utf-8",
    )


def compose_layers(layer_images: dict[str, Image.Image], specs: list[LayerSpec], visible_overrides: set[str] | None = None, hidden_overrides: set[str] | None = None) -> Image.Image:
    visible_overrides = visible_overrides or set()
    hidden_overrides = hidden_overrides or set()
    canvas = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
    for spec in specs:
        show = spec.default_visible
        if spec.layer_id in visible_overrides:
            show = True
        if spec.layer_id in hidden_overrides:
            show = False
        if show:
            canvas.alpha_composite(layer_images[spec.layer_id])
    return canvas


def difference_image(a: Image.Image, b: Image.Image) -> Image.Image:
    diff = ImageChops.difference(a.convert("RGBA"), b.convert("RGBA"))
    return diff


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=SOURCE_DEFAULT)
    parser.add_argument("--output-root", type=Path, default=WORKSPACE_DEFAULT)
    args = parser.parse_args()
    source_path: Path = args.source
    output_root: Path = args.output_root
    actual_root = choose_output(output_root)
    actual_root.mkdir(parents=True, exist_ok=False)
    metadata = actual_root / "07_metadata"
    metadata.mkdir(parents=True, exist_ok=True)

    reasons: list[str] = []
    preflight: dict[str, object] = {
        "source_path": str(source_path),
        "output_path": str(actual_root),
        "requested_output_path": str(REQUESTED_OUTPUT),
        "source_exists": source_path.is_file(),
        "source_readable": False,
        "output_writable": False,
        "requested_output_writable": False,
        "source_width": None,
        "source_height": None,
        "source_color_mode": None,
        "source_has_alpha": False,
        "source_sha256": None,
        "available_image_tools": ["Pillow", "built-in imagegen/view_image"],
        "available_psd_tools": ["Node ag-psd 30.2.0", "pngjs 7.0.0"],
        "preflight_status": "failed",
        "failure_reasons": reasons,
    }

    if not source_path.is_file():
        reasons.append("source_missing")
    else:
        try:
            with Image.open(source_path) as opened:
                opened.load()
                preflight["source_width"], preflight["source_height"] = opened.size
                preflight["source_color_mode"] = opened.mode
                preflight["source_has_alpha"] = "A" in opened.getbands()
            preflight["source_readable"] = True
            preflight["source_sha256"] = sha256(source_path)
        except Exception as exc:  # pragma: no cover - diagnostic path
            reasons.append(f"source_decode_failed:{type(exc).__name__}:{exc}")
    if tuple((preflight["source_width"], preflight["source_height"])) != CANVAS:
        reasons.append("source_size_not_1024x1536")
    if not preflight["source_has_alpha"]:
        reasons.append("source_has_no_alpha")
    try:
        test_path = actual_root / ".write_test"
        test_path.write_bytes(b"ok")
        test_path.unlink()
        preflight["output_writable"] = True
    except Exception as exc:
        reasons.append(f"output_not_writable:{type(exc).__name__}:{exc}")
    try:
        preflight["requested_output_writable"] = os.access(REQUESTED_OUTPUT, os.W_OK)
    except OSError:
        preflight["requested_output_writable"] = False
    if not preflight["requested_output_writable"]:
        reasons.append("requested_onedrive_path_not_writable_in_current_session; staged_in_workspace")

    if reasons and any(reason in reasons for reason in ("source_missing", "source_size_not_1024x1536", "source_has_no_alpha")):
        write_json(metadata / "preflight.json", preflight)
        return 2
    preflight["preflight_status"] = "passed_with_requested_path_pending" if reasons else "passed"
    write_json(metadata / "preflight.json", preflight)

    with Image.open(source_path) as opened:
        source = opened.convert("RGBA")
    master, master_alpha = create_master(source)
    classes = classify_masks(source, master_alpha)
    specs = build_specs()
    if len(specs) != 172:
        raise RuntimeError(f"Expected 172 layer specifications, received {len(specs)}")

    colors = {
        "hair": fill_color("BackHair_Base", source),
        "skin": fill_color("Head_Base", source),
        "eye": fill_color("Iris_L", source),
        "uniform": fill_color("Jacket_Back", source),
        "yellow": fill_color("ChestBow_Knot", source),
        "skirt": fill_color("Skirt_Base", source),
        "stocking": fill_color("Stocking_L", source),
        "shoe": fill_color("Shoe_L", source),
    }
    visible_masks: dict[str, Image.Image] = {}
    layer_images: dict[str, Image.Image] = {}
    layer_meta: list[dict[str, object]] = []
    layer_items_by_category: dict[str, list[tuple[str, Image.Image]]] = {}
    contour_items_by_category: dict[str, list[tuple[str, Image.Image]]] = {}
    generation_log: list[dict[str, object]] = []
    mask_owners: dict[str, str] = {}

    aligned_root = actual_root / "03_layers_aligned"
    trimmed_root = actual_root / "04_layers_trimmed"
    contours_root = actual_root / "02_contours"
    visible_root = actual_root / "07_metadata" / "visible_regions"
    for path in (aligned_root, trimmed_root, contours_root, visible_root, actual_root / "05_expression_parts", actual_root / "06_previews", actual_root / "08_failed_candidates", actual_root / "09_backups"):
        path.mkdir(parents=True, exist_ok=True)
    for category in sorted(set(CAT_DIR.values())):
        (contours_root / category).mkdir(parents=True, exist_ok=True)
        (aligned_root / category).mkdir(parents=True, exist_ok=True)
        (trimmed_root / category).mkdir(parents=True, exist_ok=True)

    source_hash = str(preflight["source_sha256"])
    for spec in specs:
        visible, fill, semantic_region, used_synthetic = layer_masks(spec, source, master_alpha, classes)
        final_mask = mask_union(visible, fill)
        image = make_layer_image(source, visible, fill, spec.layer_id)
        # The final Alpha is always explicitly rewritten from the approved mask.
        image.putalpha(final_mask)
        layer_images[spec.layer_id] = image
        visible_masks[spec.layer_id] = visible

        category = CAT_DIR[spec.group]
        aligned_path = aligned_root / category / f"{spec.layer_id}.png"
        contour_path = contours_root / category / f"{spec.layer_id}_mask.png"
        trimmed_path = trimmed_root / category / f"{spec.layer_id}.png"
        visible_path = visible_root / f"{spec.layer_id}.png"
        image.save(aligned_path)
        visible.save(visible_path)
        contour_rgb = Image.new("RGB", CANVAS, (0, 0, 0))
        contour_rgb.paste((255, 255, 255), (0, 0, CANVAS[0], CANVAS[1]), final_mask)
        contour_rgb.save(contour_path)
        box = final_mask.getbbox()
        if not box:
            # Preserve the failed candidate as an auditable artifact instead of
            # creating an empty formal layer.
            image = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
            image.save(aligned_path)
            trim_offset_x = trim_offset_y = 0
            trim_w = trim_h = 0
            qa_status = "failed"
            review_notes = "approved mask has no non-zero Alpha"
        else:
            margin = 4
            left = max(0, box[0] - margin)
            top = max(0, box[1] - margin)
            right = min(CANVAS[0], box[2] + margin)
            bottom = min(CANVAS[1], box[3] + margin)
            image.crop((left, top, right, bottom)).save(trimmed_path)
            trim_offset_x, trim_offset_y = left, top
            trim_w, trim_h = right - left, bottom - top
            # Source-visible-only layers can pass the deterministic checks;
            # inferred hidden fills and replacement shapes require review.
            qa_status = "review_required" if used_synthetic else "complete"
            review_notes = "hidden fill is an inferred safe shape; manual visual review required" if used_synthetic else "source-visible pixels copied under explicit mask"
            mask_signature = hashlib.sha1(final_mask.tobytes()).hexdigest()
            duplicate_of = mask_owners.get(mask_signature)
            if duplicate_of:
                # A repeated mask is not automatically invalid for a base
                # underpainting, but it is unsafe evidence for a named detail.
                # Mark both owners for visual review instead of silently
                # presenting duplicated content as independent layers.
                qa_status = "review_required"
                review_notes += f"; semantic mask duplicates {duplicate_of}; manual split required"
                for previous in layer_meta:
                    if previous["layer_id"] == duplicate_of:
                        previous["qa_status"] = "review_required"
                        previous["review_notes"] = str(previous["review_notes"]) + f"; semantic mask duplicates {spec.layer_id}; manual split required"
                        break
            else:
                mask_owners[mask_signature] = spec.layer_id
        visible_count = sum(visible.histogram()[1:])
        alpha_count = sum(final_mask.histogram()[1:])
        bbox = bbox_dict(final_mask)
        fill_box = bbox_dict(fill)
        fill_description = "none; source-visible pixels only"
        if fill_box != (0, 0, 0, 0):
            fill_description = f"inferred fill for {semantic_region}; mask bbox {fill_box}; no sensitive anatomy"
        overlap = 16 if spec.group in ("face", "eyes", "mouth") else 24 if spec.group in ("arms", "clothes") else 32 if spec.group in ("hair_back", "hair_front", "skirt", "legs") else 8
        confidence = 0.98 if not used_synthetic else 0.62
        if spec.group == "extensions" and spec.expression_variant not in ("underlay", None):
            confidence = 0.48
        manifest_entry = {
            "layer_id": spec.layer_id,
            "chinese_name": spec.chinese_name,
            "group": spec.group,
            "parent": spec.parent,
            "z_order": spec.z_order,
            "canvas_width": CANVAS[0],
            "canvas_height": CANVAS[1],
            "bbox_x": bbox[0], "bbox_y": bbox[1], "bbox_width": bbox[2] - bbox[0], "bbox_height": bbox[3] - bbox[1],
            "trim_offset_x": trim_offset_x, "trim_offset_y": trim_offset_y,
            "pivot_x": 512, "pivot_y": 768,
            "default_visible": spec.default_visible,
            "expression_variant": spec.expression_variant,
            "action_variant": spec.action_variant,
            "source_visible_region": str(visible_path.relative_to(actual_root)).replace("\\", "/"),
            "occlusion_fill_description": fill_description,
            "occlusion_confidence": confidence,
            "overlap_margin_px": overlap,
            "recommended_deformer": spec.recommended_deformer,
            "recommended_parameters": spec.recommended_parameters,
            "aligned_png_path": str(aligned_path.relative_to(actual_root)).replace("\\", "/"),
            "trimmed_png_path": str(trimmed_path.relative_to(actual_root)).replace("\\", "/"),
            "contour_path": str(contour_path.relative_to(actual_root)).replace("\\", "/"),
            "generation_model": "local-pixel-preservation" if not used_synthetic else "local-safe-fill-inference",
            "generation_task_id": f"local-{uuid.uuid4().hex[:12]}",
            "seed": None,
            "retry_count": 0,
            "qa_status": qa_status,
            "review_notes": review_notes,
            "visible_pixel_count": visible_count,
            "alpha_pixel_count": alpha_count,
            "trim_width": trim_w,
            "trim_height": trim_h,
        }
        layer_meta.append(manifest_entry)
        generation_log.append({"layer_id": spec.layer_id, "attempt": 1, "model": manifest_entry["generation_model"], "status": qa_status, "visible_pixel_count": visible_count, "alpha_pixel_count": alpha_count})
        layer_items_by_category.setdefault(category, []).append((spec.layer_id, image))
        contour_items_by_category.setdefault(category, []).append((spec.layer_id, final_mask))

    save_reference_images(actual_root, source_path, source, master, master_alpha, specs, visible_masks, colors)
    make_docs(actual_root, specs, REQUESTED_OUTPUT, actual_root, source_hash)
    for category, items in contour_items_by_category.items():
        category_overview(contours_root, items, f"{category}_overview.png", "mask")
    for category, items in layer_items_by_category.items():
        category_overview(aligned_root, items, f"{category}_overview.png", "image")

    hierarchy = {
        "Root": {
            "Head": {"Face": [], "Eyes": {"L": [], "R": [], "Shared": []}, "Mouth": [], "Hair": {"Back": [], "Front": [], "Ribbons": []}},
            "Body": {"Uniform": [], "ChestBow": [], "Arms": {"L": [], "R": [], "Shared": []}, "Skirt": [], "Legs": {"L": [], "R": [], "Shared": []}},
            "Extensions": [],
        }
    }
    for entry in layer_meta:
        parent = str(entry["parent"])
        bucket = parent.split("/")[-1]
        if bucket in ("L", "R", "Shared"):
            bucket_key = "/".join(parent.split("/")[-2:])
        else:
            bucket_key = bucket
        # The manifest remains the authoritative flat representation; this
        # compact hierarchy index avoids silently losing a layer in PSD groups.
        hierarchy.setdefault("layers_by_parent", {}).setdefault(parent, []).append(entry["layer_id"])
    z_order = [{"layer_id": spec.layer_id, "z_order": spec.z_order, "default_visible": spec.default_visible} for spec in specs]
    write_json(metadata / "hierarchy.json", hierarchy)
    write_json(metadata / "z_order.json", z_order)
    write_json(metadata / "manifest.json", {
        "project": "AyachiNeneDeskPet",
        "actual_output_path": str(actual_root),
        "requested_output_path": str(REQUESTED_OUTPUT),
        "source_path": str(source_path),
        "source_sha256": source_hash,
        "canvas_width": CANVAS[0], "canvas_height": CANVAS[1],
        "base_target_layers": 145, "extension_target_layers": 27,
        "advanced_expression_action_enabled": True,
        "layers": layer_meta,
    })
    write_json(metadata / "generation_log.json", {"source_sha256": source_hash, "attempts": generation_log})

    # Default reconstructed image and visual QA artifacts.
    previews = actual_root / "06_previews"
    reconstructed = compose_layers(layer_images, specs)
    master.save(previews / "master_for_comparison.png")
    reconstructed.save(previews / "reconstructed.png")
    overlay = Image.blend(master.convert("RGBA"), reconstructed.convert("RGBA"), 0.5)
    overlay.save(previews / "source_overlay_comparison.png")
    diff = difference_image(master, reconstructed)
    diff.save(previews / "visible_difference.png")
    white_a = Image.new("RGBA", CANVAS, (255, 255, 255, 255)); white_a.alpha_composite(reconstructed)
    black_a = Image.new("RGBA", CANVAS, (0, 0, 0, 255)); black_a.alpha_composite(reconstructed)
    seam = ImageChops.difference(white_a, black_a)
    seam.save(previews / "alpha_seam_check.png")
    category_overview(previews, [(spec.layer_id, layer_images[spec.layer_id]) for spec in specs], "layer_overview.png", "image")
    category_overview(previews, [(spec.layer_id, visible_masks[spec.layer_id]) for spec in specs], "contour_overview.png", "mask")

    expressions = previews / "expressions"
    expressions.mkdir(parents=True, exist_ok=True)
    normal_eye_layers = {spec.layer_id for spec in specs if spec.group == "eyes" and spec.expression_variant == "normal"}
    normal_brows = {"Brow_L_Normal", "Brow_R_Normal"}
    expression_sets = {
        "Neutral": (set(), set()),
        "Happy": ({"Mouth_SmileClosed", "Mouth_SmileCorner_L", "Mouth_SmileCorner_R"}, {"Mouth_ClosedLine"}),
        "Angry": ({"Brow_L_Angry", "Brow_R_Angry", "Mouth_FrownClosed"}, normal_brows | {"Mouth_ClosedLine"}),
        "Sad": ({"Brow_L_Sad", "Brow_R_Sad", "Mouth_FrownClosed"}, normal_brows | {"Mouth_ClosedLine"}),
        "Surprised": ({"Mouth_O_Small", "Mouth_Inner"}, {"Mouth_ClosedLine"}),
        "Embarrassed": ({"Mouth_SmileClosed", "Blush_L", "Blush_R"}, {"Mouth_ClosedLine"}),
        "EyesClosed": ({"ClosedEye_L", "ClosedEye_R"}, normal_eye_layers),
        "SmileEyesClosed": ({"ClosedEyeSmile_L", "ClosedEyeSmile_R", "Mouth_SmileClosed"}, normal_eye_layers | {"Mouth_ClosedLine"}),
        "MouthOpen": ({"Mouth_Inner", "Mouth_UpperTeeth", "Mouth_Tongue"}, {"Mouth_ClosedLine"}),
        "SmallO": ({"Mouth_O_Small"}, {"Mouth_ClosedLine"}),
    }
    for expression, (shown, hidden) in expression_sets.items():
        compose_layers(layer_images, specs, shown, hidden).save(expressions / f"{expression}.png")

    expression_parts = actual_root / "05_expression_parts"
    expression_parts.mkdir(parents=True, exist_ok=True)
    expression_entries = [
        {
            "layer_id": spec.layer_id,
            "expression_variant": spec.expression_variant,
            "action_variant": spec.action_variant,
            "default_visible": spec.default_visible,
            "aligned_png_path": f"03_layers_aligned/{CAT_DIR[spec.group]}/{spec.layer_id}.png",
            "trimmed_png_path": f"04_layers_trimmed/{CAT_DIR[spec.group]}/{spec.layer_id}.png",
        }
        for spec in specs
        if spec.expression_variant not in (None, "normal") or spec.action_variant is not None
    ]
    write_json(expression_parts / "expression_parts_manifest.json", {
        "note": "Expression/action source parts are stored in the formal aligned and trimmed layer directories; this index preserves their mutually exclusive variants.",
        "layers": expression_entries,
    })

    movement = previews / "movement_checks"
    movement.mkdir(parents=True, exist_ok=True)
    movements = {
        "eyeball_move": ({"Iris_L": (8, 0, 0), "Iris_R": (8, 0, 0), "Pupil_L": (8, 0, 0), "Pupil_R": (8, 0, 0)}, "眼球平移"),
        "eyes_closed": ({"ClosedEye_L": (0, 0, 0), "ClosedEye_R": (0, 0, 0)}, "眼睛闭合"),
        "mouth_open": ({"Mouth_Inner": (0, 4, 0)}, "嘴巴张合"),
        "brow_move": ({"Brow_L_Normal": (0, -8, 0), "Brow_R_Normal": (0, -8, 0)}, "眉毛移动"),
        "bang_sway": ({"Bang_Center": (8, 0, 2), "Ahoge_Tip": (10, 0, 4)}, "刘海呆毛摆动"),
        "long_hair_sway": ({"LongSideHair_L": (-10, 0, -2), "LongSideHair_R": (10, 0, 2)}, "长发摆动"),
        "arm_raise_l": ({"Sleeve_L_Upper": (0, -12, -3), "Hand_L_Base": (0, -18, -3)}, "画面左侧手臂抬起"),
        "arm_raise_r": ({"Sleeve_R_Upper": (0, -12, 3), "Hand_R_Base": (0, -18, 3)}, "画面右侧手臂抬起"),
        "elbow_bend": ({"Sleeve_L_Lower": (8, 0, 6), "Sleeve_R_Lower": (-8, 0, -6)}, "肘部弯曲"),
        "wrist_rotate": ({"Hand_L_Base": (0, 0, 8), "Hand_R_Base": (0, 0, -8)}, "手腕旋转"),
        "legs_apart": ({"Stocking_L": (-8, 0, -2), "Stocking_R": (8, 0, 2)}, "双腿分开"),
        "knee_bend": ({"Knee_L_Joint": (-3, 10, 4), "Knee_R_Joint": (3, 10, -4)}, "膝部弯曲"),
        "skirt_sway": ({"Skirt_Base": (8, 0, 2), "Pleat_Center": (8, 0, 2)}, "裙褶摆动"),
        "body_tilt": ({"Jacket_Front_L": (0, 0, -2), "Jacket_Front_R": (0, 0, -2), "Skirt_Base": (0, 0, -2)}, "身体倾斜"),
    }
    for filename, movement_entry in movements.items():
        changes = movement_entry[0]
        # The neutral composite is already validated.  Overlaying only the
        # moved parts makes these previews fast and keeps their purpose clear:
        # they expose likely gaps, but are not formal animation output.
        canvas = reconstructed.copy()
        for layer_id, (dx, dy, angle) in changes.items():
            image = layer_images.get(layer_id)
            if image is None:
                continue
            if angle:
                image = image.rotate(angle, resample=Image.Resampling.BICUBIC, center=(512, 768), expand=False)
            if dx or dy:
                shifted = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
                shifted.alpha_composite(image, (int(dx), int(dy)))
                image = shifted
            canvas.alpha_composite(image)
        canvas.save(movement / f"{filename}.png")

    all_alpha = reconstructed.getchannel("A")
    master_core = master_alpha.point(lambda value: 255 if value >= 64 else 0)
    reconstructed_core = all_alpha.point(lambda value: 255 if value >= 64 else 0)
    hard_missing = ImageChops.subtract(master_core, reconstructed_core)
    hard_extra = ImageChops.subtract(reconstructed_core, master_core)
    visible_diff_mask = Image.new("L", CANVAS, 0)
    visible_diff_pixels = visible_diff_mask.load()
    master_pixels = master.load()
    reconstructed_pixels = reconstructed.load()
    visible_difference_count = 0
    for y in range(CANVAS[1]):
        for x in range(CANVAS[0]):
            source_pixel = master_pixels[x, y]
            output_pixel = reconstructed_pixels[x, y]
            if source_pixel[3] < 64:
                continue
            rgb_delta = max(abs(source_pixel[index] - output_pixel[index]) for index in range(3))
            alpha_delta = abs(source_pixel[3] - output_pixel[3])
            if rgb_delta > 12 or alpha_delta > 40:
                visible_diff_pixels[x, y] = 255
                visible_difference_count += 1
    visible_diff_bbox = visible_diff_mask.getbbox()
    layer_counts = {status: sum(1 for entry in layer_meta if entry["qa_status"] == status) for status in ("complete", "failed", "review_required", "not_started")}
    qa = {
        "canvas": {"width": CANVAS[0], "height": CANVAS[1]},
        "layer_count": len(layer_meta),
        "status_counts": layer_counts,
        "reconstruction": {
            "missing_core_alpha_pixels": sum(1 for value in hard_missing.getdata() if value > 0),
            "extra_core_alpha_pixels": sum(1 for value in hard_extra.getdata() if value > 0),
            "visible_difference_pixels_thresholded": visible_difference_count,
            "source_visible_difference_bbox": visible_diff_bbox,
            "reconstructed_alpha_bbox": all_alpha.getbbox(),
        },
        "notes": [
            "This is a static layered-material check, not Cubism binding verification.",
            "Inferred hidden fills and replacement features remain review_required.",
        ],
        "layers": [{"layer_id": entry["layer_id"], "qa_status": entry["qa_status"], "alpha_pixel_count": entry["alpha_pixel_count"], "bbox": [entry["bbox_x"], entry["bbox_y"], entry["bbox_width"], entry["bbox_height"]]} for entry in layer_meta],
    }
    write_json(metadata / "qa_results.json", qa)

    report = actual_root / "FINAL_REPORT.md"
    status = "COMPLETE_BASE_AND_EXTENDED" if layer_counts["failed"] == 0 and layer_counts["review_required"] == 0 else "PARTIAL_REVIEW_REQUIRED"
    report.write_text(
        "# AyachiNene Live2D 素材包最终报告\n\n"
        f"- 实际输出版本：`{actual_root.name}`\n"
        f"- 输入 SHA-256：`{source_hash}`\n"
        f"- 基础目标图层数：145\n- 扩展目标图层数：27\n- 实际生成图层数：{len(layer_meta)}\n"
        f"- complete：{layer_counts['complete']}\n- failed：{layer_counts['failed']}\n- review_required：{layer_counts['review_required']}\n"
        f"- PSD：待 Node 构建与重新读取验证\n- 重建图：已生成；缺失核心 Alpha 像素 {qa['reconstruction']['missing_core_alpha_pixels']}\n"
        "- 表情预览：已生成 10 组静态组合\n- 运动兼容性：已生成 14 组静态平移/旋转检查\n"
        "- 已知限制：未进行 Cubism Editor 网格、绑定、物理或 moc3 导出；隐藏补画不代表官方隐藏设计。\n"
        f"- 最终结论：`{status}`\n",
        encoding="utf-8",
    )
    print(json.dumps({"output": str(actual_root), "layers": len(layer_meta), "status": status, "review_required": layer_counts["review_required"], "failed": layer_counts["failed"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
