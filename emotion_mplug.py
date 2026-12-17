"""
基于中文 mPLUG VQA 模型的实时人脸情绪识别
每5秒识别一次所有检测到的人脸
模型路径：model/mplug_visual-question-answering_coco_base_zh
"""

import cv2
import torch
from PIL import Image
from modelscope.pipelines import pipeline
from modelscope.utils.constant import Tasks
import os
import sys
import time
import hashlib
import numpy as np
from collections import deque

# 检测 GPU
device = "cuda" if torch.cuda.is_available() else "cpu"
print(f"使用设备: {device}")
if device == "cuda":
    print(f"GPU: {torch.cuda.get_device_name(0)}")

# MediaPipe 人脸检测（兼容新旧 API）
try:
    import mediapipe as mp
    mp_face_detection = mp.solutions.face_detection
    MEDIAPIPE_OLD_API = True
    print("使用 MediaPipe 旧版 API")
except (AttributeError, ImportError):
    MEDIAPIPE_OLD_API = False
    print("使用 MediaPipe 新版 API")
    import mediapipe as mp
    from mediapipe.tasks.python import vision
    from mediapipe.tasks.python.core import BaseOptions

# ========== 配置 ==========
MODEL_PATH = "model/mplug_visual-question-answering_coco_base_zh"  # 本地模型路径

# 情绪映射表（中文 -> 显示用英文）
EMOTION_MAP = {
    "快乐": "Happy", "悲伤": "Sad", "愤怒": "Angry",
    "惊讶": "Surprise", "恐惧": "Fear", "厌恶": "Disgust",
    "中性": "Neutral", "未知": "Unknown"
}
# 用于匹配模型输出的中文关键词列表
EMOTION_KEYWORDS = list(EMOTION_MAP.keys())

DETECTION_CONFIDENCE = 0.5
RECOGNITION_INTERVAL_SEC = 5      # 每5秒识别一次
FACE_CACHE_TIMEOUT = 5.0          # 人脸缓存时间（秒），与识别间隔一致

# ========== 加载模型 ==========
print(f"加载中文 mPLUG VQA 模型: {MODEL_PATH}")
try:
    pipeline_vqa = pipeline(
        Tasks.visual_question_answering,
        model=MODEL_PATH,
        device=device
    )
    print("模型加载成功")
except Exception as e:
    print(f"模型加载失败: {e}")
    sys.exit(1)

# ========== 初始化人脸检测 ==========
if MEDIAPIPE_OLD_API:
    face_detection = mp_face_detection.FaceDetection(min_detection_confidence=DETECTION_CONFIDENCE)
else:
    model_file = "blaze_face_short_range.tflite"
    if not os.path.exists(model_file):
        import urllib.request
        url = "https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite"
        print(f"下载人脸检测模型...")
        urllib.request.urlretrieve(url, model_file)

    base_options = BaseOptions(model_asset_path=model_file)
    options = vision.FaceDetectorOptions(base_options=base_options, min_detection_confidence=DETECTION_CONFIDENCE)
    face_detector = vision.FaceDetector.create_from_options(options)

def get_face_id(bbox_data, frame_shape):
    """生成人脸唯一ID"""
    if MEDIAPIPE_OLD_API:
        h, w = frame_shape[:2]
        x = int(bbox_data.xmin * w)
        y = int(bbox_data.ymin * h)
        width = int(bbox_data.width * w)
        height = int(bbox_data.height * h)
    else:
        x = int(bbox_data.origin_x)
        y = int(bbox_data.origin_y)
        width = int(bbox_data.width)
        height = int(bbox_data.height)

    # 降低精度，相近位置视为同一人
    x, y = x // 20 * 20, y // 20 * 20
    face_str = f"{x}_{y}_{width}_{height}"
    return hashlib.md5(face_str.encode()).hexdigest()[:6]

def preprocess_face(face_roi):
    """
    优化人脸预处理：
    - 添加边缘 padding 以包含更多面部特征
    - 调整尺寸到 224x224，使用高质量插值
    - 转换为 RGB PIL 格式
    """
    h, w = face_roi.shape[:2]
    pad = int(min(h, w) * 0.2)  # 20% padding
    # 如果 padding 后尺寸过小，适当调整
    face_roi_padded = cv2.copyMakeBorder(face_roi, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=[0,0,0])
    face_resized = cv2.resize(face_roi_padded, (224, 224), interpolation=cv2.INTER_CUBIC)
    face_rgb = cv2.cvtColor(face_resized, cv2.COLOR_BGR2RGB)
    face_pil = Image.fromarray(face_rgb).convert("RGB")
    return face_pil

def recognize_emotion(face_pil):
    """
    使用中文 mPLUG VQA 模型进行情绪识别
    返回情绪中文标签
    """
    # 使用更明确的指令，要求只输出一个词
    question = "请判断这张人脸的情绪，只输出一个词，从以下选项中选择：快乐、悲伤、愤怒、惊讶、恐惧、厌恶、中性。不要输出其他任何文字。"
    input_data = {
        'image': face_pil,
        'question': question
    }
    try:
        result = pipeline_vqa(input_data)
        answer = result.get('text', result.get('answer', ''))
        print(f"[DEBUG] 模型原始输出: {answer}")  # 打印原始输出，用于调试
        # emotion = "未知"
        # for keyword in EMOTION_KEYWORDS:
        #     if keyword in answer:
        #         emotion = keyword
        #         break
        return answer
    except Exception as e:
        print(f"推理错误: {e}")
        return answer
        return "未知"

def extract_faces(frame):
    """快速人脸检测，返回 (x, y, x2, y2, bbox, face_roi) 列表"""
    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    h, w, _ = frame.shape
    faces = []

    if MEDIAPIPE_OLD_API:
        results = face_detection.process(rgb_frame)
        if results and results.detections:
            for detection in results.detections:
                bbox = detection.location_data.relative_bounding_box
                x = max(0, int(bbox.xmin * w))
                y = max(0, int(bbox.ymin * h))
                x2 = min(w, x + int(bbox.width * w))
                y2 = min(h, y + int(bbox.height * h))
                if x2 > x and y2 > y:
                    faces.append((x, y, x2, y2, bbox, frame[y:y2, x:x2]))
    else:
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
        results = face_detector.detect(mp_image)
        if results and results.detections:
            for detection in results.detections:
                bbox = detection.bounding_box
                x = max(0, int(bbox.origin_x))
                y = max(0, int(bbox.origin_y))
                x2 = min(w, int(bbox.origin_x + bbox.width))
                y2 = min(h, int(bbox.origin_y + bbox.height))
                if x2 > x and y2 > y:
                    faces.append((x, y, x2, y2, bbox, frame[y:y2, x:x2]))

    return faces

def realtime_camera():
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("无法打开摄像头")
        return

    # 降低摄像头分辨率提高帧率，同时保持足够清晰度
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    cap.set(cv2.CAP_PROP_FPS, 30)

    print("实时情绪识别已启动（中文 mPLUG VQA 模型）")
    print(f"识别间隔: {RECOGNITION_INTERVAL_SEC} 秒")
    print("按 Q 键退出 | 按 S 键保存截图")

    face_cache = {}  # face_id -> (emotion, timestamp, bbox)
    last_recognition_time = time.time()
    fps_deque = deque(maxlen=30)

    while True:
        loop_start = time.time()

        ret, frame = cap.read()
        if not ret:
            break

        # 人脸检测
        faces = extract_faces(frame)
        display_frame = frame.copy()

        # 当前时间
        now = time.time()
        # 判断是否需要识别（每隔 RECOGNITION_INTERVAL_SEC 秒）
        need_recognition = (now - last_recognition_time) >= RECOGNITION_INTERVAL_SEC

        if faces:
            # 为当前帧中每个人脸准备数据
            face_items = []  # 存储 (face_id, x, y, x2, y2, bbox, face_roi)
            for x, y, x2, y2, bbox, face_roi in faces:
                face_id = get_face_id(bbox, frame.shape)
                face_items.append((face_id, x, y, x2, y2, bbox, face_roi))

            # 如果需要识别，对所有检测到的人脸进行推理
            if need_recognition:
                # 预处理所有人脸
                face_pils = []
                valid_indices = []
                for idx, (face_id, x, y, x2, y2, bbox, face_roi) in enumerate(face_items):
                    face_pil = preprocess_face(face_roi)
                    face_pils.append(face_pil)
                    valid_indices.append(idx)

                # 逐个推理（mPLUG pipeline 不支持批量）
                if face_pils:
                    print(f"开始识别 {len(face_pils)} 张人脸...")
                    for idx, face_pil in zip(valid_indices, face_pils):
                        face_id, x, y, x2, y2, bbox, _ = face_items[idx]
                        emotion = recognize_emotion(face_pil)
                        print(f"识别 [{face_id}]: {emotion}")
                        # 更新缓存
                        face_cache[face_id] = (emotion, now, (x, y, x2, y2))
                # 更新上次识别时间
                last_recognition_time = now

            # 显示所有人脸（使用缓存中的情绪）
            for face_id, x, y, x2, y2, bbox, _ in face_items:
                # 获取缓存中的情绪（可能还未更新，但已有旧值）
                emotion, _, _ = face_cache.get(face_id, ("未知", 0, (0,0,0,0)))
                # 绘制
                color = (0, 255, 0) if emotion not in ["未知", "检测中..."] else (0, 165, 255)
                cv2.rectangle(display_frame, (x, y), (x2, y2), color, 2)
                display_text = EMOTION_MAP.get(emotion, emotion)
                cv2.putText(display_frame, display_text, (x, y-10),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
        else:
            cv2.putText(display_frame, "No Face", (10, 30),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
            face_cache.clear()  # 无人脸时清空缓存

        # 计算 FPS
        fps_deque.append(1.0 / (time.time() - loop_start))
        avg_fps = sum(fps_deque) / len(fps_deque)

        # 显示信息
        cv2.putText(display_frame, f"FPS: {avg_fps:.1f}", (10, 60),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
        cv2.putText(display_frame, f"Device: {device}", (10, 80),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
        cv2.putText(display_frame, f"Faces: {len(faces)}", (10, 100),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
        # 显示距离下次识别还有多少秒
        time_to_next = max(0, RECOGNITION_INTERVAL_SEC - (now - last_recognition_time))
        cv2.putText(display_frame, f"Next in: {time_to_next:.1f}s", (10, 120),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 1)

        cv2.imshow('mPLUG Emotion Recognition (Q to quit)', display_frame)

        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'):
            break
        elif key == ord('s'):
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            cv2.imwrite(f"screenshot_{timestamp}.jpg", display_frame)
            print(f"截图已保存")

    cap.release()
    cv2.destroyAllWindows()
    if not MEDIAPIPE_OLD_API:
        face_detector.close()
    print("程序已退出")

def main():
    realtime_camera()

if __name__ == "__main__":
    main()