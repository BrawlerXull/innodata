import json, os, re, subprocess, sys, urllib.request
S = os.path.dirname(os.path.abspath(__file__))
key = os.environ["DEEPGRAM_API_KEY"]  # never commit the key
import imageio_ffmpeg
FF = imageio_ffmpeg.get_ffmpeg_exe()
scenes = json.load(open(os.path.join(S, "script.json")))
os.makedirs(os.path.join(S, "audio"), exist_ok=True)
def dur(p):
    out = subprocess.run([FF, "-i", p], capture_output=True, text=True).stderr
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", out).groups()
    return int(h) * 3600 + int(m) * 60 + float(s)
for sc in scenes:
    mp3 = os.path.join(S, "audio", sc["id"] + ".mp3")
    if not os.path.exists(mp3):
        req = urllib.request.Request("https://api.deepgram.com/v2/speak?model=flux-naveen-en",
            data=json.dumps({"text": sc["text"]}).encode(),
            headers={"Authorization": "Token " + key, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as r:
            open(mp3, "wb").write(r.read())
    wav = mp3[:-4] + ".wav"
    subprocess.run([FF, "-y", "-loglevel", "error", "-i", mp3, "-ar", "48000", "-ac", "2", wav], check=True)
    sc["duration"] = round(dur(wav), 3)
    print(f'{sc["id"]:12s} {sc["duration"]:6.2f}s')
json.dump(scenes, open(os.path.join(S, "timeline.json"), "w"), indent=1)
print("total", round(sum(s["duration"] for s in scenes), 1))
