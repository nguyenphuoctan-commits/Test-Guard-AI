"""Small, resolution-independent graphics for the exam workspace."""
from PIL import Image, ImageDraw

NAVY = "#193552"
TEAL = "#08796F"
GOLD = "#FFBC55"
MINT = "#68D6BD"


def study_art():
    image = Image.new("RGBA", (960, 520))
    d = ImageDraw.Draw(image)
    d.ellipse((202, 23, 758, 501), "#C9EDE4")
    d.ellipse((103, 447, 858, 498), "#AFDBD3")
    for x, y, r, color in [(124, 199, 27, GOLD), (829, 130, 21, TEAL),
                           (313, 60, 15, TEAL), (744, 243, 14, GOLD)]:
        d.polygon([(x,y-r),(x+6,y-6),(x+r,y),(x+6,y+6),(x,y+r),
                   (x-6,y+6),(x-r,y),(x-6,y-6)], color)
    # Stacked textbooks with alternating spines and ribbon bookmarks.
    for x, y, c, left in [(215,382,TEAL,True), (249,310,GOLD,False), (232,238,NAVY,True)]:
        d.rounded_rectangle((x,y,x+461,y+78), 30, c)
        a, b = (x+58,x+463) if left else (x-2,x+401)
        d.rounded_rectangle((a,y+12,b,y+66), 15, "#FFFCF4")
        d.line((a+18,y+37,b-12,y+37), "#DDDCD3", 4)
        for dx in (23,34):
            u = x+dx if left else x+461-dx
            d.line((u,y+17,u,y+60), "#FFFFFF", 4)
    d.polygon([(540,339),(580,339),(580,406),(560,390),(540,406)], "#F36F56")
    # Mortarboard and tassel.
    d.rounded_rectangle((320,135,590,243), 39, TEAL)
    d.polygon([(226,122),(456,37),(689,122),(456,209)], NAVY)
    d.line((456,121,647,155,647,225), GOLD, 9)
    d.ellipse((442,110,470,130), GOLD)
    d.ellipse((632,204,662,234), GOLD)
    d.polygon([(647,213),(626,273),(669,273)], GOLD)
    # Desk plant.
    for box, color in [((717,271,779,394),TEAL), ((774,287,832,397),MINT),
                       ((756,222,798,371),"#289B89")]:
        d.ellipse(box, color)
    d.rounded_rectangle((725,369,826,460),18,"#E88159")
    d.rounded_rectangle((715,352,836,383),10,"#FFAA78")
    return image.resize((240,130), Image.Resampling.LANCZOS)


def badge(kind, color):
    image = Image.new("RGBA", (120,120))
    d = ImageDraw.Draw(image)
    line = dict(fill=color, width=8)
    if kind == 0:
        d.ellipse((25,15,66,56), outline=color,width=8)
        d.arc((8,66,84,135),180,360,**line)
        d.arc((57,19,94,56),270,90,**line)
        d.arc((45,66,111,129),282,360,**line)
    elif kind == 1:
        d.line((28,105,28,16,92,16,77,42,92,68,28,68),joint="curve",**line)
    elif kind == 2:
        d.arc((28,20,92,84),180,360,**line)
        d.line((32,48,25,77,16,86,104,86,95,77,88,48),**line)
        d.line((60,10,60,21),**line)
        d.arc((46,82,74,108),0,180,**line)
    else:
        d.rounded_rectangle((22,20,98,107),10,outline=color,width=7)
        d.rounded_rectangle((41,10,79,33),7,fill=color)
        d.line((39,65,55,81,83,50),**line)
    return image.resize((30,30),Image.Resampling.LANCZOS)
