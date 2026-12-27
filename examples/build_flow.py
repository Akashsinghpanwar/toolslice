"""Generate a compact README diagram from measured ToolSlice example output."""
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from toolslice import project

ROOT = Path(__file__).resolve().parents[1]
FONT = Path("/usr/share/fonts/truetype/dejavu")


def render():
    raw = json.loads((ROOT / "examples/issues.json").read_text())
    policy = json.loads((ROOT / "examples/policy.json").read_text())
    result = project(raw, policy, encoding="o200k_base")
    before, after = result.source_tokens, result.output_tokens
    count = len(raw["issues"])
    retained = len(result.value["issues"])
    reduction = 100 * (before - after) / before
    img = Image.new("RGB",(1100,570),"#0e1626")
    draw = ImageDraw.Draw(img)
    white, muted, cyan, green, orange = "#f4f7fb", "#b5c4d8", "#6cd5fa", "#78e8b4", "#ffb985"
    def text(x,y,s,size=24,color=white,bold=False):
        font=ImageFont.truetype(str(FONT / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")), size)
        draw.text((x,y),s,font=font,fill=color)
    def rounded(x,y,w,h,color,outline=None):
        draw.rounded_rectangle((x,y,x+w,y+h),radius=16,fill=color,outline=outline,width=2 if outline else 1)
    text(32,23,"TOOLSLICE  /  TYPED TOOL OUTPUTS",21,cyan,True)
    text(32,63,"Same records. Less context.",43,white,True)
    text(32,119,"Synthetic issue-list example • o200k_base literal JSON tokens",24,muted)
    rounded(32,175,330,235,"#1a2940","#344967")
    rounded(385,175,330,235,"#192b3b","#397d91")
    rounded(738,175,330,235,"#15372f","#44866d")
    text(48,193,"RAW TOOL RESPONSE",20,orange,True)
    text(48,229,f"{before:,} tokens",34,white,True)
    text(48,285,"20 issue records",25,white)
    text(48,322,"IDs, titles, states +",22,muted)
    text(48,351,"verbose descriptions",22,muted)
    text(401,193,"TRUSTED CONTRACT",20,cyan,True)
    text(401,231,"Select + validate",30,white,True)
    text(401,288,"Keep approved fields",22,muted)
    text(401,320,"Keep every row",22,muted)
    text(401,352,"Check exact budget",22,muted)
    text(754,193,"PROJECTED RESULT",20,green,True)
    text(754,229,f"{after:,} tokens",34,white,True)
    text(754,285,f"{retained}/{count} rows retained",25,green,True)
    text(754,324,f"{reduction:.2f}% fewer",25,white,True)
    text(754,355,"literal JSON tokens",22,muted)
    # Proportional output-size comparison. Both bars share a scale.
    text(34,432,"Raw JSON",20,muted,True)
    text(34,468,"Projected",20,muted,True)
    draw.rounded_rectangle((178,435,1040,451),radius=6,fill="#cc8a5f")
    draw.rounded_rectangle((178,472,178+round(862*after/before),488),radius=6,fill=green)
    rounded(32,512,1036,39,"#233047")
    text(47,519,"Missing required field or over budget? Refuse the result. No raw fallback.",21,white,True)
    return img


if __name__ == "__main__":
    render().quantize(colors=128).save(ROOT / "docs/projection-flow.png",optimize=True)
