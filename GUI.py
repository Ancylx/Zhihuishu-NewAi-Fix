import configparser
import os
import subprocess
import sys
import threading
from tkinter import ttk, messagebox
import tkinter as tk
import sv_ttk

# === 配置文件初始化 ===
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
config = configparser.ConfigParser()
config_file = os.path.join(BASE_DIR, "config.ini")
if os.path.isfile(config_file):
    config.read(config_file, encoding="utf-8")
elif os.path.isfile(os.path.join(BASE_DIR, "config.ini.example")):
    config.read(os.path.join(BASE_DIR, "config.ini.example"), encoding="utf-8")

# === 默认配置 ===
default_driver = "Edge"
default_exepath = ""


def _resolve_launch_target():
    """优先查找同目录或 dist/Autovisor 下的 Autovisor.exe，找不到时回退到源码启动。"""
    candidates = [
        os.path.join(BASE_DIR, "Autovisor.exe"),
        os.path.join(BASE_DIR, "dist", "Autovisor", "Autovisor.exe"),
    ]
    for exe_path in candidates:
        if os.path.isfile(exe_path):
            return [exe_path], os.path.dirname(exe_path)
    return [sys.executable, os.path.join(BASE_DIR, "Autovisor.py")], BASE_DIR


def _start_autovisor():
    cmd, cwd = _resolve_launch_target()
    subprocess.Popen(cmd, cwd=cwd)


# === 事件函数 ===
def show_help():
    help_text = (
        "【必要配置说明】\n"
        "账号密码：可选项，如留空需在打开浏览器后手动登录\n"
        "课程链接：支持智慧共享课、翻转课、融合共享课、新版融合 AI 学习页（/stuStudy/aiStudy）及 AI 智慧课\n"
        "时长限制：程序运行的最大时间（分钟），0 表示不限\n"
        "倍速播放：最大 1.8（平台限制）\n\n"
        "【选填功能】\n"
        "自动跳过验证码：自动完成滑动验证\n"
        "隐藏浏览器窗口：将浏览器移出屏幕后台刷课\n"
        "静音播放：关闭视频声音\n\n"
        "【启动方式】\n"
        "推荐直接双击运行 Autovisor.exe，或在当前界面保存配置后启动。"
    )
    messagebox.showinfo('使用说明', help_text)


def launch_script():
    messagebox.showinfo('启动中', '准备刷课！')
    _start_autovisor()


def launch_script_in_thread():
    threading.Thread(target=launch_script, daemon=True).start()


def launch_direct():
    def run():
        messagebox.showinfo('提示', '已记录配置，开始刷课')
        _start_autovisor()

    threading.Thread(target=run, daemon=True).start()


def read_inputs():
    return {
        "username": username_entry.get(),
        "password": password_entry.get(),
        "course_url": course_entry.get(),
        "limit_time": time_limit_entry.get(),
        "speed": speed_entry.get(),
        "auto_captcha": verify_var.get(),
        "hide_window": hide_var.get(),
        "mute": mute_var.get()
    }


def save_and_run():
    inputs = read_inputs()
    for section in ('course-url', 'user-account', 'browser-option', 'script-option', 'course-option'):
        if not config.has_section(section):
            config.add_section(section)
    config.set('course-url', 'URL1', inputs['course_url'])
    config.set('user-account', 'username', inputs['username'])
    config.set('user-account', 'password', inputs['password'])
    config.set('browser-option', 'driver', default_driver)
    config.set('browser-option', 'exe_path', default_exepath)
    config.set('script-option', 'enableautocaptcha', inputs['auto_captcha'])
    config.set('script-option', 'enablehidewindow', inputs['hide_window'])
    config.set('course-option', 'limitmaxtime', inputs['limit_time'])
    config.set('course-option', 'limitspeed', inputs['speed'])
    config.set('course-option', 'soundoff', inputs['mute'])

    with open(config_file, 'w', encoding="utf-8") as f:
        config.write(f)

    launch_script_in_thread()


# === GUI 构建 ===
root = tk.Tk()
root.title("Autovisor - 智慧树刷课助手 (by loory)")
root.geometry("660x500+80+60")
root.resizable(False, False)
sv_ttk.set_theme("light")
ttk.Label(root, text="Autovisor 智慧树刷课助手", font=("Microsoft YaHei", 20)).pack(pady=(20, 2))
ttk.Label(root, text="by loory", font=("Microsoft YaHei", 10)).pack(pady=(0, 12))

frame = ttk.Frame(root)
frame.pack()

# 必填项
ttk.Label(frame, text="必要配置:", font=("Microsoft YaHei", 15)).grid(row=0, column=1)

ttk.Label(frame, text="手机号：", font=("Microsoft YaHei", 10)).grid(row=1, column=1)
username_entry = ttk.Entry(frame)
username_entry.grid(row=1, column=3)

ttk.Label(frame, text="密码：", font=("Microsoft YaHei", 10)).grid(row=2, column=1)
password_entry = ttk.Entry(frame, show='*')
password_entry.grid(row=2, column=3)

ttk.Label(frame, text="课程链接：", font=("Microsoft YaHei", 10)).grid(row=3, column=1)
course_entry = ttk.Entry(frame)
course_entry.grid(row=3, column=3)

ttk.Label(frame, text="时长限制：", font=("Microsoft YaHei", 10)).grid(row=4, column=1)
time_limit_entry = ttk.Entry(frame)
time_limit_entry.grid(row=4, column=3)

ttk.Label(frame, text="倍速：", font=("Microsoft YaHei", 10)).grid(row=5, column=1)
speed_entry = ttk.Entry(frame)
speed_entry.grid(row=5, column=3)

ttk.Label(frame, text="").grid(row=6, column=1, pady=15)

# 初始化选项变量
verify_var = tk.StringVar(value="False")
hide_var = tk.StringVar(value="False")
mute_var = tk.StringVar(value="False")

# 自动跳过验证码
ttk.Label(frame, text="可选配置:", font=("Microsoft YaHei", 15)).grid(row=6, column=1)
ttk.Label(frame, text="自动跳过验证码：", font=("Microsoft YaHei", 10)).grid(row=7, column=1)
ttk.Radiobutton(frame, text="True", variable=verify_var, value="True").grid(row=7, column=3, sticky="w")
ttk.Radiobutton(frame, text="False", variable=verify_var, value="False").grid(row=7, column=3, sticky="e")

# 隐藏浏览器窗口
ttk.Label(frame, text="隐藏浏览器窗口：", font=("Microsoft YaHei", 10)).grid(row=8, column=1)
ttk.Radiobutton(frame, text="True", variable=hide_var, value="True").grid(row=8, column=3, sticky="w")
ttk.Radiobutton(frame, text="False", variable=hide_var, value="False").grid(row=8, column=3, sticky="e")

# 静音播放
ttk.Label(frame, text="静音播放(闭嘴)：", font=("Microsoft YaHei", 10)).grid(row=9, column=1)
ttk.Radiobutton(frame, text="True", variable=mute_var, value="True").grid(row=9, column=3, sticky="w")
ttk.Radiobutton(frame, text="False", variable=mute_var, value="False").grid(row=9, column=3, sticky="e")

# 按钮区域 - 使用Frame包装并调整布局
button_frame = ttk.Frame(root)
button_frame.pack(pady=20)  # 统一控制按钮区域的外边距

# 左侧按钮
save_button = ttk.Button(button_frame, text="保存配置并开始刷课", command=save_and_run)
save_button.pack(side=tk.LEFT, padx=10)

# 中间按钮（新增）
help_button = ttk.Button(button_frame, text="查看帮助", command=show_help)
help_button.pack(side=tk.LEFT, padx=10, expand=True)  # expand=True让按钮居中

# 右侧按钮
direct_button = ttk.Button(button_frame, text="我填过了，直接启动", command=launch_direct)
direct_button.pack(side=tk.RIGHT, padx=10)

# 回车绑定
root.bind('<Return>', lambda event: save_and_run())

root.mainloop()
