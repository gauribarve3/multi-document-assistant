# pyrefly: ignore [missing-import]
from PIL import Image, ImageDraw

# Open the thumbnail image
img = Image.open("brag-output/thumbnail.jpg").convert("RGBA")

# Create a transparent overlay layer for drawing semi-transparent shapes
overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
draw = ImageDraw.Draw(overlay)

# Circle center and radius
cx, cy = 960, 540
radius = 120

# Draw semi-transparent circle with white border
draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=(0, 0, 0, 180), outline=(255, 255, 255, 255), width=6)

# Triangle coordinates (pointing right, slightly offset to the right for visual balance)
draw.polygon([(cx - 30, cy - 50), (cx - 30, cy + 50), (cx + 50, cy)], fill=(255, 255, 255, 255))

# Combine overlay and base image
final_img = Image.alpha_composite(img, overlay).convert("RGB")
final_img.save("brag-output/thumbnail_with_play.jpg", "JPEG", quality=95)
print("Saved thumbnail_with_play.jpg successfully!")
