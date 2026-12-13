"""Generate the silent competition film using the published subtitle timeline."""
from __future__ import annotations

import argparse
from functools import lru_cache
import io
import json
import math
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"
SOURCE = OUT / "review"
FF = imageio_ffmpeg.get_ffmpeg_exe()
W, H = 1920, 1080
FPS = 25
BG, PANEL, BORDER = "#0b1727", "#12273b", "#274359"
WHITE, MUTED, TEAL = "#f3f8ff", "#adc1d4", "#56e5c1"
YELLOW, RED, BLUE = "#ffc56a", "#ff8284", "#85baff"
DATA = json.loads((SOURCE / "evidence.json").read_text(encoding="utf-8"))


def subtitle_timeline(path):
    def to_frame(timestamp):
        h, m, s = timestamp.split(":")
        sec, ms = s.split(",")
        milliseconds = ((int(h)*60 + int(m))*60 + int(sec))*1000 + int(ms)
        return round(milliseconds * FPS / 1000)

    cues = []
    previous = 0
    for block in path.read_text(encoding="utf-8-sig").strip().split("\n\n"):
        index, timing, caption = block.split("\n", 2)
        start, end = map(to_frame, timing.split(" --> "))
        if start != previous or end <= start or int(index) != len(cues) + 1:
            raise ValueError(f"Invalid scene timing at cue {index}")
        cues.append((caption, end - start))
        previous = end
    return cues


CUES = subtitle_timeline(ROOT / "subtitles.srt")
CASES = DATA["cases"]
ROWS = DATA["c1"]
TITLES = [
    "这颗电容，能扛住 52 V 吗？", "裕量哨兵", "确认编辑器已连接", "从工程副本提取设计数据",
    "从位号追到电源轨", "一份网表，三种输入电压", "40 V 时，裕量刚好踩线", "52 V 时，原方案越限",
    "换料前，先算出耐压边界", "把候选额定值代回原电路", "再看电阻，功耗随电压平方增长", "分开报告违规和未知项",
    "器件缺少耐压，依据从哪里来？", "同一份手册，两种电压上限", "拿掉证据，结论随之改变",
    "让智能助手直接调用审查工具", "三个工程，三种可复验的结论", "带着自己的工程再试一次",
]
CHAPTERS = ["设计问题", "设计问题", "接入验证", "工程导出", "器件定位", "工况设置", "降额规则", "风险拦截",
            "候选选型", "工况复验", "功率检查", "不确定性", "手册抽取", "证据溯源", "异常处理", "智能助手", "验收结果", "复现入口"]


@lru_cache(None)
def font(px, face):
    files = {"regular": "msyh.ttc", "bold": "msyhbd.ttc", "mono": "consola.ttf", "numbers": "consolab.ttf"}
    return ImageFont.truetype("C:/Windows/Fonts/" + files[face], px)


def text(x, y, s, size=36, col=WHITE, face="regular", limit=1740, anchor="lm"):
    face_obj = font(size, face)
    while face_obj.getlength(s) > limit and size > 21:
        size -= 1
        face_obj = font(size, face)
    if face_obj.getlength(s) > limit + 1:
        raise ValueError(f"Text overflow: {s}")
    draw.text((x, y), s, fill=col, font=face_obj, anchor=anchor)


def panel(x, y, w, h, fill=PANEL):
    draw.rounded_rectangle((x, y, x+w, y+h), 22, fill, BORDER, 2)


def line(x, y, x2, y2, col=BORDER, width=2):
    draw.line((x,y,x2,y2), col, width)


def console(x, y, w, h, rows, step=68):
    panel(x, y, w, h, "#08111f")
    for i, color in enumerate([RED, YELLOW, TEAL]):
        draw.ellipse((x+36+32*i, y+27, x+50+32*i, y+41), color)
    text(x+w-32, y+33, "CLI   /   实测摘录", 24, MUTED, "regular", anchor="rm")
    line(x, y+68, x+w, y+68)
    for j, (s, col) in enumerate(rows):
        text(x+38, y+125+step*j, s, 37, col, "mono" if s.isascii() else "regular", w-76)


def metric(x, y, w, heading, value, detail, col=TEAL):
    panel(x,y,w,320)
    text(x+40,y+59,heading,34,MUTED,"bold",w-80)
    text(x+40,y+163,value,82,col,"numbers" if value.isascii() else "bold",w-80)
    text(x+40,y+263,detail,32,WHITE,"regular",w-80)


def schematic():
    # Viewport on the P1 branch in the native EDA PNG, not a reconstructed drawing.
    panel(90,300,860,547)
    raw = Image.open(SOURCE / "page.png")
    if raw.width != 2400:
        raise ValueError("Check exported page resolution")
    img.paste(raw.crop((684,385,1504,795)),(110,320))
    text(126,786,"JLCEDA PRO   /   Board1    ·    "+DATA["page"],30,MUTED,"mono")
    text(916,786,"原理图局部",29,TEAL,"bold",anchor="rm")


def chart(index):
    panel(90,304,1740,557)
    text(137,365,"C1   /   耐压占用率",34,MUTED,"bold")
    x, span = 395, 1030
    for ratio, color, label in [(0.8,YELLOW,"临界 80%"),(1,RED,"违规 100%")]:
        xx=x+int(span*ratio)
        text(xx,365,label,30,color,"bold",anchor="mm")
        for yy in range(417,785,15):
            line(xx,yy,xx,yy+7,color,2)
    for k,r in enumerate(ROWS):
        y=479+117*k
        text(140,y,r["input"],50,WHITE,"numbers")
        if index==6 and k==2:
            text(x,y,"下一步检查上限工况",33,MUTED)
            continue
        col=[TEAL,YELLOW,RED][k]
        draw.rounded_rectangle((x,y-19,x+int(span*r["original"]),y+19),9,col)
        text(1587,y,f'{r["original"]:.0%}',48,col,"numbers",anchor="rm")
        text(1743,y,r["severity"],35,col,"bold",anchor="rm")
    text(138,811,"判定规则     应力 ÷ 额定值    ·    达到 80% 判临界，达到 100% 判违规",29,MUTED)
    if index==7:
        text(1770,811,"exit code 1",33,RED,"numbers",anchor="rm")


def draw_scene(i):
    global img,draw
    img=Image.new("RGB",(W,H),BG)
    draw=ImageDraw.Draw(img)
    for x in range(0,W,60):
        for y in range(0,922,60):
            draw.point((x,y),"#345169")
    draw.line([(90,73),(110,73),(124,46),(142,96),(157,64),(171,73),(188,73)],TEAL,6)
    text(215,69,"裕量哨兵",36,WHITE,"bold")
    text(408,72,"MARGIN SENTINEL   /   v"+DATA["version"],29,MUTED,"numbers")
    text(1825,69,f"{CHAPTERS[i]}     {i+1:02} / {len(CUES)}",30,TEAL,"bold",anchor="rm")
    line(90,134,1830,134)
    text(88,213,TITLES[i],70,WHITE,"bold")
    if i in (0,4):
        schematic()
        text(1030,373,"C1   /   100 nF",46,TEAL,"numbers")
        text(1030,509,"50 V",128,WHITE,"numbers")
        text(1030,614,"器件属性   ·   Voltage Rating",36,MUTED)
        line(1030,682,1820,682)
        text(1030,765,"36 V    →    52 V" if i==0 else "VIN_40V    /    GND",57,YELLOW,"bold")
    elif i==1:
        text(94,328,"嘉立创 EDA 专业版  /  原理图电气裕量审查 Agent",46,MUTED)
        for k,(h,v,d) in enumerate([("01   输入",".eprj3","读取工程副本"),("02   判定","U · P · I","耐压、功率与电流"),("03   交付","HTML","工况矩阵与证据")]):
            metric(90+590*k,437,560,h,v,d)
        text(95,836,"面向硬件工程师   /   投板前审查   ·   设计变更复验",33,TEAL)
    elif i==2:
        console(90,314,1150,504,[("$ python -m margin_sentinel.cli doctor --probe",TEAL),
                (f'version         "{DATA["eda"]}"',WHITE),
                ("connected       "+json.dumps(DATA["connected"]),TEAL),
                ("versionMatch    "+json.dumps(DATA["versionMatch"]),TEAL),
                ("ok              true",WHITE)],76)
        metric(1272,314,558,"Windows   /   CLI","已连接","临时会话验证成功")
        text(1278,715,"自检结束后关闭探测会话",33,MUTED)
        text(1278,775,"下步打开 .eprj3 工程副本",33,WHITE)
    elif i==3:
        case=CASES["marginal"]
        console(90,300,1740,265,[("$ python -m margin_sentinel.cli scan --project",TEAL),
               ("  cases/marginal/"+case["project"],WHITE)])
        for k,(ext,label) in enumerate([("enet","网表"),("csv","物料清单")]):
            f=case["files"][ext]
            x=90+888*k
            panel(x,604,852,244)
            text(x+36,659,label,34,TEAL,"bold")
            text(x+36,730,f["name"],40,WHITE,"numbers")
            text(x+36,798,str(f["bytes"])+" bytes   /   SHA256  "+f["sha256"][:12],29,MUTED,"mono")
    elif i==5:
        console(90,310,1740,528,[("$ python -m margin_sentinel.cli scan",TEAL),
                ("  --project cases/marginal/"+CASES["marginal"]["project"],WHITE),
                ("  --study demo/conditions.json --fail-on violation",TEAL),
                ("",WHITE),('  "conditions": { "降压": {"VIN_40V": 36}, "上限": {"VIN_40V": 52} }',YELLOW),
                ("  原工程基准 40 V   /   仅覆盖分析条件，原文件保持不变",MUTED)])
    elif i in (6,7):
        chart(i)
    elif i==8:
        text(96,350,"目标   /   52 V 工况下，耐压占用率严格低于 80%",40,MUTED)
        text(93,516,"52 V  ÷  0.80  =  65 V",102,WHITE,"bold")
        line(93,642,1810,642)
        text(93,747,"65 V 仍然临界",49,YELLOW,"bold")
        text(870,747,"候选耐压    "+ROWS[-1]["new_rating"],54,TEAL,"bold")
    elif i==9:
        panel(90,303,1740,555)
        for x,s in [(150,"电源轨"),(532,"原方案   /   50 V"),(1042,"候选   /   80 V"),(1550,"复验")]:
            text(x,375,s,35,MUTED,"bold")
        for k,r in enumerate(ROWS):
            y=494+122*k
            line(140,y-62,1780,y-62)
            text(151,y,r["input"],50,WHITE,"numbers")
            text(533,y,f'{r["original"]:.0%}',54,[TEAL,YELLOW,RED][k],"numbers")
            text(1044,y,f'{r["candidate"]:.0%}',54,TEAL,"numbers")
            text(1550,y,"通过",39,TEAL,"bold")
        text(95,899,"只改变 C1 的额定值假设，未写回工程。封装、温升与瞬态需另外核实。",30,MUTED)
    elif i==10:
        text(92,333,CASES["violation"]["project"],36,MUTED,"mono")
        text(94,505,"P  =  U² / R  =  48² / 1000",85,WHITE,"bold")
        text(97,684,"2.304 W",106,RED,"numbers")
        text(740,683,"额定功率仅 "+DATA["power"]["limit"],55,YELLOW,"bold")
        text(97,830,"R1   /   1 kΩ   /   VIN_48V  →  GND",39,MUTED,"bold")
    elif i==11:
        metric(90,365,840,"R1   /   功率违规",DATA["power"]["ratio_text"],"优先核查阻值、功率等级和发热",RED)
        metric(964,365,866,"R3   /   网络 $1N5","2 项待确认","缺少电压，无法可靠计算耐压和功耗",YELLOW)
        text(96,800,"下一步    对照原理图确认节点电压，再用 --rail 复验。",38,WHITE)
    elif i==12:
        text(94,328,"合成网表   /   U1 · IP5306   /   宿主响应回放",40,TEAL,"bold")
        console(90,418,1740,407,[("$ python -m margin_sentinel.cli scan --netlist examples/study/bus.enet",WHITE),
              ("  --config examples/study/config.json --study examples/study/plan.json",WHITE),
              ("  --llm host --llm-responses docs/host-run/ip5306-responses.json",TEAL),
              ("  输入证据    fixtures/datasheets/C181692.txt",MUTED)])
    elif i==13:
        trace=DATA["host"]
        metric(90,334,840,"第 7 节   /   推荐工作条件","5.5 V","输入电压最大值，需单独核对工作范围",YELLOW)
        metric(963,334,867,"第 6 节   /   极限参数",f'{trace["voltage"]:g} V',"用于本例的 VIN 耐压检查",TEAL)
        text(95,746,f'{trace["source"]}    /    第 {trace["line"]} 行    /    端口输入电压范围   VIN   −0.3 ~ 6 V',37,WHITE)
        text(95,834,"数值与单位匹配只能辅助定位，仍需核对引脚和适用条件。",32,MUTED)
    elif i==14:
        metric(90,351,840,"有宿主响应   /   候选方案",DATA["host"]["with_source"],"U1   ·   4.7 V / 6 V   ·   78.3%",TEAL)
        metric(963,351,867,"移除宿主响应   /   关闭缓存",DATA["host"]["without_source"],"U1   ·   缺少额定电压",YELLOW)
        text(95,787,"可复现的异常处理    /    保留待确认项，不猜测缺失值。",40,WHITE)
    elif i==15:
        console(90,309,1740,531,[("$ python demo/show_mcp.py",TEAL),(DATA["mcp"][0],WHITE),
                (DATA["mcp"][1].split("：")[0],WHITE),("  margin_sentinel_scan_netlist  /  examples/offline/demo.enet",BLUE),
                (DATA["mcp"][2],YELLOW),("  JSON  +  Markdown",MUTED)])
    elif i==16:
        for k,(name,description,color) in enumerate([("normal","5 项通过",TEAL),("marginal","1 项临界，4 项通过",YELLOW),("violation","1 违规，1 临界，2 待确认，1 通过",RED)]):
            case=CASES[name]
            metric(90+k*590,377,561,name+"   /   .eprj3",case["verdict"].upper(),description,color)
        text(90,797,"原工程基准工况    /    Windows · JLCEDA Pro "+DATA["eda"],36,MUTED)
    else:
        text(94,359,"github.com/xiexu-fengshuang/margin-sentinel",59,TEAL,"numbers")
        line(90,467,1830,467)
        text(96,552,"离线报告       demo/bus.study.html",44,WHITE,"bold")
        text(96,650,"复现说明       docs/STUDY.md   ·   demo/README.md",40,WHITE)
        text(94,817,"#嘉立创EDA AI生态热身赛",45,YELLOW,"bold")
    line(0,933,W,933)
    text(960,1002,CUES[i][0],43,WHITE,"bold",1760,"mm")
    return img


def stamp(frames):
    ms=frames*1000//FPS
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"


def animated_frame(scene, still, frame):
    """Reveal real results in reading order without interpolating measured values."""
    t = frame / FPS
    result = still.copy()
    pen = ImageDraw.Draw(result)
    if scene in (0, 4):
        # Focus on C1 at its native coordinates in the exported P1 viewport.
        r = 65 + round(4 * math.sin(t * 3))
        pen.ellipse((757-r, 518-r, 757+r, 518+r), outline="#007a76", width=5)
    if scene in (2, 3, 5, 12, 15):
        top, step, lines, width = {
            2: (439,76,5,1150), 3: (425,68,2,1740), 5: (435,68,6,1740),
            12: (543,68,4,1740), 15: (434,68,6,1740)
        }[scene]
        for row in range(lines):
            if t < 0.3 + row * 0.48:
                y = top + row * step
                pen.rectangle((118, y-29, 90+width-20, y+29), fill="#08111f")
    if scene in (6, 7):
        for row, entry in enumerate(ROWS):
            if (scene == 6 and row == 2) or (scene == 7 and row != 2):
                continue
            y = 479 + row * 117
            progress = min(1, max(0, (t - 0.35 - (row if scene == 6 else 0) * 1.1) / 0.95))
            if progress < 1:
                x = 395 + int(1030*entry["original"]*(1-(1-progress)**3))
                pen.rectangle((x, y-39, 1760, y+39), fill=PANEL)
                for xx, col in [(1219,YELLOW), (1425,RED)]:
                    if x <= xx:
                        for yy in range(y-32,y+28,15):
                            pen.line((xx,yy,xx,yy+7),fill=col,width=2)
    if scene == 9:
        for row in range(3):
            if t < 0.6 + row * 0.7:
                y = 494 + 122*row
                pen.rectangle((1000,y-51,1760,y+51),fill=PANEL)
    if scene == 3 and t < 1.6:
        pen.rectangle((85,600,1840,855),fill=BG)
    if scene == 2 and t < 1.8:
        pen.rectangle((1265,310,1840,840),fill=BG)
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--preview",action="store_true")
    args=parser.parse_args()
    if len(TITLES)!=len(CUES):
        raise ValueError("Check scene count")
    stills=[]
    frames=[]
    subs=[]
    count=0
    for i, (caption, length) in enumerate(CUES):
        still = draw_scene(i)
        stills.append(still)
        if i == 0:
            animated_frame(0, still, 0).save(OUT / "cover.png")
        if args.preview:
            still.thumbnail((800, 450))
            still.save(OUT / f"preview{i}.png")
        subs.append(f"{i+1}\n{stamp(count)} --> {stamp(count+length)}\n{caption}\n")
        frames.append(length)
        count += length
    (OUT/"subtitles.srt").write_text("\n".join(subs),encoding="utf-8")
    print(f"{count} frames, {count/FPS:.2f}s",flush=True)
    if args.preview:
        return
    # Lossless stills with short dissolves. Durations follow the subtitle timeline.
    enc=subprocess.Popen([FF,"-v","error","-y","-f","image2pipe","-framerate",str(FPS),"-vcodec","png","-i","-",
        "-an","-c:v","libx264","-threads","5","-preset","veryfast","-crf","17",
        "-pix_fmt","yuv420p","-movflags","+faststart",
        str(OUT/"review.mp4")],stdin=subprocess.PIPE)
    def encode(im):
        raw=io.BytesIO()
        im.save(raw,"PNG",compress_level=2)
        return raw.getvalue()
    with enc.stdin:
        for i,(still,n) in enumerate(zip(stills,frames)):
            print(f"Scene {i+1} / {len(stills)}",flush=True)
            duration = {0: 3, 2: 2.5, 3: 2, 4: 4, 5: 3, 6: 2.6, 7: 1.5, 9: 2.5, 12: 2, 15: 3}.get(i, 0)
            start = 6 if i else 0
            first = animated_frame(i,still,0)
            for f in range(start):
                enc.stdin.write(encode(Image.blend(previous,first,(f+1)/7)))
            end = max(start,min(n,math.ceil(duration*FPS)))
            for f in range(start,end,2):
                packet=encode(animated_frame(i,still,f))
                enc.stdin.write(packet*min(2,end-f))
            previous=animated_frame(i,still,n)
            packet=encode(previous)
            for _ in range(end,n):
                enc.stdin.write(packet)
    if enc.wait():
        raise RuntimeError("Video encoding failed")
    subprocess.run([FF,"-v","error","-xerror","-i",str(OUT/"review.mp4"),"-f","null","-"],check=True)


if __name__=="__main__":
    main()
