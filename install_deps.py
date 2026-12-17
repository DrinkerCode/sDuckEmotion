import os
import sys
import subprocess
import ctypes

def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except:
        return False

def install_pytesseract():
    print("正在安装 pytesseract...")
    subprocess.run([sys.executable, "-m", "pip", "install", "pytesseract", "-i", "https://pypi.tuna.tsinghua.edu.cn/simple"], check=True)
    print("pytesseract 安装成功！")

def check_tesseract():
    try:
        subprocess.run(["tesseract", "--version"], capture_output=True, check=True)
        print("Tesseract OCR 已安装！")
        return True
    except:
        print("Tesseract OCR 未安装！")
        print("请从 https://github.com/UB-Mannheim/tesseract/wiki 下载并安装 Tesseract OCR")
        print("安装时请选择中文语言包")
        return False

if __name__ == "__main__":
    if not is_admin():
        print("请以管理员身份运行此脚本！")
        sys.exit(1)
    
    try:
        import pytesseract
        print("pytesseract 已安装！")
    except ImportError:
        install_pytesseract()
    
    check_tesseract()
    
    print("配置完成！按任意键退出...")
    input()