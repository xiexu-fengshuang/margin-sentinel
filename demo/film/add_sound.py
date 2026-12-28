"""Attach the contest mix to a verified silent render without re-encoding its picture."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from imageio_ffmpeg import get_ffmpeg_exe


DEMO = Path(__file__).resolve().parents[1]
RENDER = DEMO / "out" / "contest-film"
PUBLISHED = DEMO / "margin-sentinel-contest.mp4"
RATE = 48000


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ff(*args):
    return subprocess.check_output([get_ffmpeg_exe(), "-nostdin", "-v", "error", "-xerror", *args])


def packet_hash(path, stream):
    # Hash elementary stream payloads, excluding the container and interleaving.
    line = ff("-i", path, "-map", f"0:{stream}:0", "-c", "copy", "-f", "hash", "-hash", "sha256", "-")
    return line.decode("ascii").strip().removeprefix("SHA256=")


def timing(proof):
    return [(part["source"], part["at_s"], part["length_s"])
            for key in ("shots", "subtitle_spans") for part in proof[key]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wav", type=Path, help="Use a new full-length PCM mix instead of the published AAC.")
    args = parser.parse_args()
    picture = RENDER / "contest.mp4"
    evidence = "contest-evidence.json"
    proof = json.loads((RENDER / evidence).read_text(encoding="utf-8"))
    hashes = proof["sha256"]
    if sha(picture) != hashes["contest"] or "sound" in proof:
        parser.error("Recheck the silent render with record_contest.cjs --verify-render first.")
    if args.wav:
        audio = args.wav.resolve()
        if audio.suffix.lower() != ".wav":
            parser.error("Supply a WAV mix.")
        codec = ["-c:a", "aac", "-b:a", "256k", "-ar", str(RATE), "-ac", "2"]
    else:
        audio = PUBLISHED
        published = json.loads((DEMO / evidence).read_text(encoding="utf-8"))
        if (sha(audio) != published["sha256"]["contest"] or timing(proof) != timing(published)
                or hashes["srt_lf"] != published["sha256"]["srt_lf"]):
            parser.error("Published film or subtitle timing changed. Check the mix before reusing it.")
        codec = ["-c:a", "copy"]

    dest = RENDER / "sound"
    dest.mkdir(exist_ok=True)
    name = PUBLISHED.name
    if audio in ((dest / name).resolve(), (dest / evidence).resolve()):
        parser.error("Keep the input mix outside the output files.")
    with TemporaryDirectory(dir=dest) as tmp:
        film = Path(tmp) / name
        ff("-i", picture, "-i", audio, "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", *codec,
           "-metadata:s:a:0", "handler_name=Sound effects", "-movflags", "+faststart", film)
        video_hash = packet_hash(film, "v")
        if video_hash != packet_hash(picture, "v"):
            raise ValueError("Video payload changed")
        audio_hash = packet_hash(film, "a")
        if not args.wav and audio_hash != published["sha256"]["audio_packets"]:
            raise ValueError("Published AAC payload changed")
        samples = proof["duration_s"] * RATE
        pcm = ff("-i", film, "-map", "0:a:0", "-ar", str(RATE), "-ac", "2", "-f", "s16le", "-")
        if len(pcm) != samples * 4 or not any(pcm):
            raise ValueError("Expected non-silent, full-length stereo audio")
        hashes.update(silent_master=hashes["contest"], contest=sha(film),
                      video_packets=video_hash, audio_packets=audio_hash)
        proof["sound"] = {"codec": "AAC-LC", "channels": 2, "sample_rate": RATE, "samples_per_channel": samples}
        source = Path(__file__).read_bytes().replace(b"\r\n", b"\n")
        proof["sources_lf"]["demo/film/add_sound.py"] = hashlib.sha256(source).hexdigest()
        meta = Path(tmp) / evidence
        meta.write_text(json.dumps(proof, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        film.replace(dest / name)
        meta.replace(dest / evidence)
    print(dest / name, hashes["contest"])


if __name__ == "__main__":
    main()
