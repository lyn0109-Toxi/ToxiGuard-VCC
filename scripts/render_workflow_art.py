"""Rebuild VCC's small PNG illustrations (requires Pillow for asset authoring only)."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parents[1] / "assets" / "workflow"
SIZE = 256

PALETTES = {
    "method": ("#d6ebff", "#e7e9fd", "#18478a", "#4384dc"),
    "intake": ("#cef2ee", "#e0f7f0", "#12625d", "#22a798"),
    "validation": ("#ffe4b4", "#fff0d9", "#85461c", "#df8b37"),
    "dashboard": ("#e1d9ff", "#f3e8fc", "#573b8a", "#9271de"),
    "response": ("#d8efc9", "#e7f7d9", "#2a6140", "#5a9c57"),
}

def rgb(value):
    return tuple(int(value[i:i+2], 16) for i in (1, 3, 5))

def tile(name, palette):
    first, last, ink, accent = palette
    image = Image.new("RGBA", (SIZE, SIZE))
    mask = Image.new("L", image.size)
    ImageDraw.Draw(mask).rounded_rectangle((9, 9, 246, 246), 54, fill=255)
    grad = Image.new("RGBA", image.size)
    paint = ImageDraw.Draw(grad)
    start, end = rgb(first), rgb(last)
    for y in range(SIZE):
        mix = y / (SIZE - 1)
        paint.line((0, y, SIZE, y), fill=tuple(round(a + (b-a)*mix) for a,b in zip(start,end))+(255,))
    paint.ellipse((150, -20, 300, 139), fill=(255, 255, 255, 120))
    paint.arc((1, 118, 164, 282), 180, 340, fill="#ffffff", width=3)
    paint.arc((13, 133, 140, 260), 180, 340, fill="#ffffff", width=2)
    backing = Image.alpha_composite(Image.new("RGBA", image.size, first), grad)
    image.paste(backing, (0, 0), mask)
    shadow = Image.new("RGBA", image.size)
    ImageDraw.Draw(shadow).ellipse((60, 189, 202, 222), fill=(*rgb(ink), 57))
    image = Image.alpha_composite(image, shadow.filter(ImageFilter.GaussianBlur(11)))
    d = ImageDraw.Draw(image)
    white = "#fbfdff"
    def box(bounds, r=13, fill=white, stroke=ink, weight=6):
        d.rounded_rectangle(bounds,r,fill=fill,outline=stroke,width=weight)
    def path(points, color=ink, weight=7):
        d.line(points, fill=color,width=weight,joint="curve")
        r=weight//2
        for x,y in (points[0],points[-1]):
            d.ellipse((x-r,y-r,x+r,y+r),fill=color)
    def dot(x,y,r,color):
        d.ellipse((x-r,y-r,x+r,y+r),fill=color)

    if name == "method":
        d.arc((89,66,179,184),276,94,fill=ink,width=13)
        d.arc((100,78,166,171),288,82,fill=accent,width=5)
        d.polygon([(67,109),(93,52),(124,65),(99,122)],fill=white,outline=ink,width=6)
        path([(91,55),(115,65)],accent,7)
        path([(79,119),(72,134)],ink)
        box((62,145,141,160),7,accent)
        box((54,180,189,201),10,white)
        dot(139,98,11,white); dot(139,98,6,accent)
    elif name == "intake":
        box((55,91,202,191),17,accent)
        box((78,56,168,163),12)
        path([(98,81),(147,81)],accent)
        path([(98,98),(135,98)],ink,5)
        d.polygon([(52,145),(207,145),(193,193),(65,193)],fill=white,outline=ink,width=6)
        path([(129,174),(129,118)],ink,8)
        path([(111,137),(129,118),(147,137)],ink,8)
    elif name == "validation":
        box((62,53,177,194),17)
        box((78,70,161,111),9,accent,ink,5)
        path([(91,91),(107,91),(116,81),(128,96),(147,86)],white,4)
        for x in (89,119,149):
            for y in (131,156):
                box((x-7,y-6,x+7,y+7),4,accent,None,0)
        dot(170,174,31,ink)
        path([(157,173),(166,183),(185,162)],white,7)
    elif name == "dashboard":
        box((58,66,160,190),12,accent)
        box((76,52,181,180),13)
        for y in (80,102,124):
            dot(98,y,4,accent); path([(111,y),(159,y)],ink,4)
        dot(159,150,31,ink); dot(159,150,23,white)
        path([(181,173),(201,193)],ink,12)
        path([(148,150),(157,159),(171,141)],accent,6)
    elif name == "response":
        box((63,54,167,193),15)
        box((83,76,147,93),5,accent,None,0)
        for y in (115,135,155):
            path([(84,y),(143 if y<145 else 125,y)],ink,5)
        d.polygon([(128,174),(173,114),(193,128),(147,189),(122,197)],fill=accent,outline=ink,width=6)
        path([(168,122),(186,135)],white,4)
        path([(123,207),(171,207)],ink,5)

    for x,y,r in ((43,68,4),(205,55,4),(209,110,3)):
        dot(x,y,r,accent)
    return image.resize((SIZE,SIZE),Image.Resampling.LANCZOS)

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name,palette in PALETTES.items():
        tile(name,palette).save(OUT / f"{name}.png", optimize=True)
