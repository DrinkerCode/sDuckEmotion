# 小黄鸭情绪桌宠 · xiaoYagemini

> 人脸情绪识别桌面宠物系列最新一代

## 简介
小黄鸭情绪桌宠系列最新一代（xiaoYagemini）：摄像头检测人脸表情并驱动桌面宠物反馈，含语音交互与 LLM 对话。该系列历经 Faceemotion → faceLVmodel → FaceToEmotion → sDuckEmotion → xiaoYagemini 五代。

## 功能与内容
- 摄像头人脸情绪识别
- 桌面宠物形象与动作反馈
- 语音交互与 LLM 对话
- 一键启动脚本

## 技术栈
Python、PyTorch、OpenCV、语音识别/合成、DeepSeek / 百度 / 讯飞 API

## 目录结构
```text
sDuckEmotion/
├── captures/
├── model/
├── tesseract/
├── .gitignore
├── duck.png
├── egg.png
├── emotion_mplug.py
├── emotion_onece.py
├── install_deps.py
├── install.bat
├── oc_one.py
├── oc_openclaw.py
├── openclaw_start.py
├── pack.bat
├── pyproject.toml
├── run.bat
├── shuoHua.py
├── xiaoYagemini.spec
```

## 运行说明
pip install -r requirements.txt 后运行 python main.py（需准备模型文件）

## 备注
已剔除预训练模型权重（1.8GB）、可执行文件/动态库与大体积资源；硬编码的第三方 API Key 已脱敏。
本仓库由本地项目整理后上传：已剔除 node_modules、虚拟环境、构建产物、模型权重、数据库等大文件，敏感配置（.env、API Key、口令）已移除或脱敏。
