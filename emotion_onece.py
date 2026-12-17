import cv2
import torch
from PIL import Image
from modelscope.pipelines import pipeline
from modelscope.utils.constant import Tasks
import os
import sys
import time

# ========== 配置 ==========
MODEL_PATH = "model/mplug_visual-question-answering_coco_base_zh"
SAVE_DIR = "captures"  # 照片保存目录
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"

if not os.path.exists(SAVE_DIR):
    os.makedirs(SAVE_DIR)

# ========== 1. 加载模型 ==========
print(f"正在加载模型至 {DEVICE}...")
try:
    vqa_pipeline = pipeline(
        Tasks.visual_question_answering,
        model=MODEL_PATH,
        device=DEVICE
    )
except Exception as e:
    print(f"模型加载失败: {e}")
    sys.exit(1)


def run_once():
    # ========== 2. 拍照并保存 ==========
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("错误：无法访问摄像头")
        return

    # 预热摄像头（避免黑屏）
    time.sleep(0.5)
    ret, frame = cap.read()
    cap.release()

    if not ret:
        print("错误：拍照失败")
        return

    # 生成文件名并保存
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    file_path = os.path.join(SAVE_DIR, f"face_{timestamp}.jpg")
    cv2.imwrite(file_path, frame)
    print(f"照片已存至: {file_path}")

    # ========== 3. 模型识别 ==========
    print("正在分析情绪...")
    # 格式转换：BGR (OpenCV) -> RGB (PIL)
    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    pil_img = Image.fromarray(rgb_frame)

    question = "请判断这张人脸的情绪，只输出一个词：快乐、悲伤、愤怒、惊讶、恐惧、厌恶或中性。"

    try:
        start_time = time.time()
        result = vqa_pipeline({'image': pil_img, 'question': question})
        emotion = result.get('text', result.get('answer', '未知'))

        print("-" * 30)
        print(f"识别结果: {emotion}")

        print(f"耗时: {time.time() - start_time:.2f}s")
        print("-" * 30)
        return emotion
    except Exception as e:
        print(f"分析出错: {e}")
        return emotion


if __name__ == "__main__":
    run_once()