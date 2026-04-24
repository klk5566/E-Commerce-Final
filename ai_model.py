import random

# ================= STYLE DATABASE =================
fashion_data = {
    "Men": ["stylish", "premium", "modern", "trending"],
    "Women": ["elegant", "gorgeous", "fashionable", "designer"],
    "Kids": ["cute", "adorable", "colorful", "fun"]
}

occasions = [
    "party wear",
    "casual outings",
    "festivals",
    "daily wear",
    "college wear",
    "office wear"
]

# ================= AI DESCRIPTION =================
import random

def generate_ai_description(name, category, fabric, colour, user_type):

    if user_type == "new":
        templates = [
            f"Discover the {name}! This {colour} {category} made from {fabric} fabric is perfect for everyday comfort and style.",
            f"Meet the {name}, a stylish {colour} {category} crafted with soft {fabric} fabric for daily wear.",
            f"Looking for something comfortable? The {name} in {colour} {fabric} fabric is a great everyday choice.",
            f"The {name} brings together simple style and comfort with its {fabric} fabric and attractive {colour} shade.",
            f"Step into effortless fashion with the {name}. Its {fabric} material and {colour} tone make it easy to style.",
            f"Enjoy relaxed comfort with the {name}, a {colour} {category} designed with soft {fabric} fabric.",
            f"The {name} offers a perfect mix of comfort and casual fashion with breathable {fabric} fabric.",
            f"Make your daily outfit better with the {name}, featuring comfortable {fabric} material in {colour}.",
            f"Try the {name} for a stylish everyday look. Its {fabric} fabric keeps you comfortable all day.",
            f"Simple, stylish, and comfortable – the {name} in {colour} {fabric} fabric is a great wardrobe addition.",
            f"Start your style journey with the {name}, crafted in soft {fabric} fabric with a pleasant {colour} tone.",
            f"The {name} is designed for comfort lovers, using breathable {fabric} material in a classic {colour}.",
            f"Feel relaxed and stylish with the {name}, a comfortable {colour} {category} made with {fabric}.",
            f"Add a touch of everyday elegance with the {name}, featuring smooth {fabric} fabric.",
            f"The {name} makes casual dressing easy with soft {fabric} fabric and a stylish {colour} finish.",
            f"A perfect everyday essential, the {name} combines breathable {fabric} fabric with a trendy {colour}.",
            f"Comfort meets casual fashion in the {name}, designed with premium {fabric} material.",
            f"Upgrade your daily wear with the {name}, crafted in comfortable {fabric} fabric and {colour}.",
            f"The {name} is a simple yet stylish choice for anyone who values comfort and clean design.",
            f"Stay relaxed all day with the {name}, a comfortable {category} made from soft {fabric} material."
        ]

    elif user_type == "casual":
        templates = [
            f"The {name} is crafted from premium {fabric} fabric in a stylish {colour} finish, offering comfort and durability.",
            f"Designed for everyday wear, the {name} features breathable {fabric} material and a modern {colour} design.",
            f"This {category} combines durable {fabric} fabric with a sleek {colour} look for versatile styling.",
            f"The {name} offers excellent comfort thanks to its soft {fabric} material and stylish {colour} tone.",
            f"With high-quality {fabric} fabric and a refined {colour} shade, the {name} is built for modern comfort.",
            f"Stay comfortable and stylish with the {name}, featuring breathable {fabric} fabric in a classic {colour}.",
            f"The {name} blends functionality and fashion with durable {fabric} material and elegant {colour} styling.",
            f"Crafted with attention to detail, the {name} features premium {fabric} fabric and a stylish {colour} appearance.",
            f"Enjoy long-lasting comfort with the {name}, designed using soft {fabric} material and modern {colour} tones.",
            f"The {name} is a versatile {category} that pairs durable {fabric} fabric with an attractive {colour} finish.",
            f"Experience balanced comfort and style with the {name}, made from reliable {fabric} fabric.",
            f"The {name} delivers dependable quality thanks to its durable {fabric} material.",
            f"With breathable {fabric} fabric and an appealing {colour} tone, the {name} is perfect for daily wear.",
            f"The {name} offers a refined look with strong {fabric} material and elegant design.",
            f"Stay fashionable and comfortable with the {name}, designed using modern {fabric} fabric technology.",
            f"The {name} provides everyday versatility with premium {fabric} material.",
            f"Perfect for casual outings, the {name} blends durable {fabric} fabric with stylish {colour} appeal.",
            f"Built with quality {fabric} material, the {name} ensures long-lasting comfort.",
            f"The {name} combines practicality and style with breathable {fabric} fabric.",
            f"Make every outfit better with the {name}, featuring strong {fabric} material and elegant {colour} styling."
        ]

    elif user_type == "active":
        templates = [
            f"Upgrade your wardrobe with the {name}! Premium {fabric} fabric and bold {colour} styling make it stand out.",
            f"Experience superior comfort with the {name}, crafted from high-quality {fabric} fabric in a striking {colour}.",
            f"The {name} is designed for confident style, featuring durable {fabric} fabric and modern {colour} appeal.",
            f"Make a strong style statement with the {name}, a premium {colour} {category} made from quality {fabric}.",
            f"Built for performance and fashion, the {name} combines luxurious {fabric} material with a bold {colour} look.",
            f"Stand out wherever you go with the {name}, crafted from premium {fabric} fabric in an eye-catching {colour}.",
            f"The {name} delivers premium comfort and modern fashion with durable {fabric} fabric and stylish {colour}.",
            f"Elevate your outfit instantly with the {name}, designed using high-quality {fabric} material.",
            f"Choose the {name} for unmatched comfort, premium {fabric} fabric, and a confident {colour} finish.",
            f"The {name} is a must-have {category}, combining superior {fabric} material with a powerful {colour} style.",
            f"Make every moment stylish with the {name}, featuring premium {fabric} craftsmanship.",
            f"The {name} delivers elite-level comfort and modern fashion appeal.",
            f"Step up your fashion game with the {name}, made from top-grade {fabric}.",
            f"The {name} blends luxury comfort and bold styling perfectly.",
            f"Turn heads with the {name}, crafted using premium {fabric} fabric.",
            f"Push your style boundaries with the {name}, a powerful {colour} {category}.",
            f"The {name} is designed for confident personalities who value premium fashion.",
            f"Bring energy to your wardrobe with the {name} and its stylish {colour} finish.",
            f"The {name} offers premium design and long-lasting comfort.",
            f"Make a bold statement with the {name}, combining strong {fabric} material with modern styling."
        ]

    else:
        templates = [
            f"{name} made from {fabric} fabric in {colour} colour."
        ]

    return random.choice(templates)