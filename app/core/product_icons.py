"""Icons, pictures and a "home" warehouse for products, guessed from the name.

The iiko export has no categories or photos, so everything here is read from
words in the product name:

* a category (beer, meat, vegetables, ...) with an emoji for buttons and titles;
* a picture type (vodka bottle, tomato, cheese, ...): one of the flat drawings in
  ``app/static/product-icons``; used as the inline-result thumbnail when the bot
  has a public address (``PUBLIC_BASE_URL``), otherwise the Twemoji PNG of the
  category emoji is used;
* a home warehouse (bar / kitchen / meat / supplies), used only to order and
  browse products, never to reject one.
"""

from __future__ import annotations

from dataclasses import dataclass

TWEMOJI_URL = "https://cdn.jsdelivr.net/gh/jdecked/twemoji@15.1.0/assets/72x72/{code}.png"
PICTURE_PATH = "/static/product-icons/{image}.png"
DEFAULT_IMAGE = "box"


@dataclass(frozen=True)
class ProductIcon:
    key: str
    emoji: str
    image: str = DEFAULT_IMAGE
    home: str | None = None

    @property
    def thumbnail_url(self) -> str:
        code = "-".join(f"{ord(char):x}" for char in self.emoji if ord(char) != 0xFE0F)
        return TWEMOJI_URL.format(code=code)

    def picture_url(self, public_base_url: str | None) -> str:
        """The drawn picture when the bot has a public address, else the Twemoji PNG."""
        base = (public_base_url or "").strip().rstrip("/")
        if not base:
            return self.thumbnail_url
        return base + PICTURE_PATH.format(image=self.image)


@dataclass(frozen=True)
class _Category:
    key: str
    emoji: str
    home: str | None
    image: str
    words: tuple[str, ...]


# Checked in order: the first category with a word that starts a word of the name wins.
_CATEGORIES: tuple[_Category, ...] = (
    _Category("staff", "🍱", "kitchen", "plate", ("персонал",)),
    _Category("service", "💰", None, "receipt", (
        "доставка", "штраф", "сумма", "сбор", "разнитса", "бой посуды", "такси", "транспорт",
        "подарок", "шоу", "прибор", "отработка",
    )),
    _Category("tobacco", "🚬", "bar", "cigarettes", (
        "kent", "parliament", "parlament winter", "winston", "esse", "pall mall",
        "richmond", "зажигалка", "кальян",
    )),
    _Category("cleaning", "🧴", "supplies", "cleaning", (
        "белизна", "губка", "антижир", "средство", "моющ", "освежитель", "перчатк",
        "мешки для мусора", "тряпка", "сода для посуд", "марля", "хлорка", "мыло", "порошок",
        "зубочист", "стрейч",
    )),
    _Category("packaging", "📦", "supplies", "container", (
        "контейнер", "фольга", "коробка", "салфетк", "кутан", "сих", "пакет", "соусница",
        "пенопласт",
    )),
    _Category("beer", "🍺", "bar", "beer_bottle", (
        "пиво", "baltika", "tuborg", "туборг", "sarbast", "сарбаст", "carlsberg", "bud (",
        "hoegaarden", "stella", "corona", "kronenbourg", "zatecky", "жигули", "миллер",
        "barbican", "разлив",
    )),
    _Category("wine", "🍷", "bar", "wine_red", (
        "vino", "вино", "вина", "wine", "шампан", "prosecco", "brut", "moet", "chandon",
        "saperavi", "bagizagan", "antinori", "tignanello", "santa cristina", "casillero",
        "chenet", "soave", "frontera", "matua", "mas andes", "viu manent", "bordeaux",
        "nabeglavi", "le serre", "santo stefano", "barrail", "baron", "de magnol",
        "di caspico", "bramito", "prospero", "regaleali", "luche",
    )),
    _Category("spirits", "🥃", "bar", "vodka", (
        "vodka", "водка", "konyak", "коньяк", "cognac", "мартель", "ликёр", "ликер", "абцент",
        "absolut", "belluga", "chivas", "hennes", "jameson", "jamison", "jack daniels",
        "jim beam", "lable", "macallan", "bushmills", "ballantines", "label", "famous gr", "grey goose",
        "good goose", "finlandia", "findlandia", "koskenkorva", "jager", "jiger", "tequila",
        "текила", "джин", "самбука", "бейлис", "кахлуа", "апероль", "триплсек", "ром ",
        "bacardi", "chacha", "tanbour", "tanbur", "bukhara", "humo", "sayram", "siyavush",
        "сиявуш", "steklo", "kaplya", "status", "brilliant", "cristalino", "afsar", "otard",
        "dali", "major gunn", "king robert", "uzb", "gold vodka", "gold konyak", "e-factor",
        "blanc bleu", "black caiman", "bionica", "grelka", "parlament", "new uzbekistan",
        "omega", "crown", "yulduz", "ko'za", "столичная (", "чистая", "белая берёзка",
        "чистые росы", "xuxu", "top maunt", "viko", "h-p", "виски", "столичная",
    )),
    _Category("soft", "🥤", "bar", "soda", (
        "cola", "fanta", "sprite", "pepsi", "bonaqua", "chortoq", "borjomi", "боржоми", "sairme",
        "red bull", "adrenalin", "flash", "cappy", "bliss", "gardi", "fuse", "компот",
        "натахтари", "schweppes", "limonhis", "dena", "pulpy", "reo", "sochnaya", "chernogolovka",
        "мохито", "мож таба", "сок", "sok", "лимонат",
    )),
    _Category("sweets", "🍫", "kitchen", "sweets", (
        "alpen gold", "maxfun", "maks fun", "millennium", "шоколад", "конфет", "печенье",
        "пахлава", "мороженое", "желе", "чокотелла", "сгущ", "нават", "ширинлик", "топинг",
        "паста", "сироп", "джем", "орбит", "сахар", "рафинад", "мёд", "асал", "шербет",
    )),
    # The meat warehouse also takes the fish (that is where the team orders it).
    _Category("fish", "🐟", "meat", "fish", (
        "рыба", "судак", "сазан", "сом ", "сом филе", "горбуша", "семга", "скумбрия", "тунец",
        "икра", "шпрот", "сельдь", "лакка", "балик",
    )),
    _Category("meat", "🥩", "meat", "beef", (
        "мясо", "ширбоз", "бройлер", "грудка", "крылышки", "куриное", "куриный", "казы",
        "колбас", "думба", "жигар", "гурда", "илик", "язык", "барача", "канина", "гардан",
        "филе", "бон", "рибай", "тибон", "зина", "бедона", "кийик", "чинкабоб", "куфталик",
        "дона", "фарш", "рулет", "жир", "поча", "пай", "тупик", "яйцо", "тухум", "бт)",
        "курица", "цыплёнок", "голень", "печень", "курдюк", "калла", "паррак", "лахм", "паперок",
        "вагури", "чалагач",
    )),
    _Category("dairy", "🧀", "kitchen", "milk", (
        "сыр", "молоко", "сливк", "сметана", "кремчиз", "масло слив", "курут", "эрмак",
        "катык", "чакка", "хомкаймок", "шанти", "маргарин",
    )),
    _Category("spice", "🧂", "kitchen", "spices", (
        "соль", "специи", "приправа", "зира", "кардамон", "кариандр", "корица", "гваздика",
        "паприка", "орегано", "розмарин", "анис", "анзур", "ванилин", "лавровый", "желатин",
        "дрожа", "разрехритель", "соус", "кетчуп", "майонез", "горчица", "аджика", "уксус",
        "бальзамик", "соя", "масло", "ёг", "какао", "кофе", "чай", "каркаде", "лёд",
        "дым", "гель", "пюре",
    )),
    _Category("bread", "🍞", "kitchen", "bread", (
        "нон", "лепешка", "лаваш", "батон", "хлеб", "фатир", "самса", "самсача", "мука", "уни",
        "тесто", "манпар", "лапша", "макарон", "рис", "крупа", "гречка", "перловка", "мош",
        "ярма", "горох", "чечевица", "сухари", "панировка", "крахмал", "кабартма", "гармкок",
    )),
    _Category("fruit", "🍎", "kitchen", "apple", (
        "ананас", "апельсин", "арбуз", "банан", "виноград", "гранат", "грейпфрут", "груша",
        "дыня", "киви", "клубник", "лайм", "лимон", "малин", "манго", "мандарин", "манадарин",
        "персик", "хурма", "черешня", "гилос", "олмача", "яблок", "голубика", "ежевика",
        "смародина", "маракуя", "драгон", "авакадо", "анжир", "курага", "майиз", "финики",
        "черно слив", "тут", "физалист", "вишня", "кокос", "орех", "бодом", "писта",
        "фисташ", "орешк", "миндал", "кешью", "кунжут", "семечки",
    )),
    _Category("veg", "🥬", "kitchen", "cabbage", (
        "помидор", "огурц", "капуста", "картофель", "морковь", "лук", "чеснок", "баклажан",
        "перец", "тыква", "свекла", "редиска", "репка", "турп", "дайкон", "сельдерей",
        "шпинат", "рукола", "айсберг", "салат", "зелень", "кинза", "укроп", "райхон", "мята",
        "шавел", "черемша", "кудряшка", "микрозелин", "шампиньон", "вешенки", "оливки",
        "маслины", "кукуруза", "горошек", "черри", "пекинка", "имбирь", "шалгам",
    )),
)

_CROSS_CATEGORIES = {"staff", "other", "bar", "sweets"}

_OTHER = _Category("other", "🍽", None, DEFAULT_IMAGE, ())
# Unmatched Latin-named bottles are almost always bar stock.
_BAR = _Category("bar", "🍾", "bar", "vodka", ())


@dataclass(frozen=True)
class _Picture:
    image: str
    category: str
    words: tuple[str, ...]
    home: str | None = None  # overrides the category's home warehouse


# Picture types. Those of the product's own category are tried first; categories without a
# look of their own (staff meals, sweets, unknown) then try all of them, so
# «бройлер для персонала» is a staff meal drawn as a chicken.
_PICTURES: tuple[_Picture, ...] = (
    # bar
    _Picture("whisky", "spirits", (
        "виски", "whisky", "whiskey", "jameson", "jamison", "jack daniels", "jim beam", "chivas",
        "macallan", "bushmills", "ballantines", "label", "lable", "famous gr",
    )),
    _Picture("cognac", "spirits", (
        "коньяк", "konyak", "cognac", "мартель", "hennes", "otard", "gold konyak", "chacha",
        "brandy", "бренди",
    )),
    _Picture("liqueur", "spirits", (
        "ликёр", "ликер", "бейлис", "кахлуа", "апероль", "самбука", "jager", "jiger", "абцент",
        "триплсек", "tequila", "текила", "джин", "ром ", "bacardi",
    )),
    _Picture("champagne", "wine", ("шампан", "prosecco", "brut", "moet", "chandon", "asti", "игрист")),
    _Picture("wine_white", "wine", (
        "белое", "белый", "white", "soave", "santa cristina", "chardonnay", "sauvignon",
        "pinot grigio", "riesling", "matua",
    )),
    _Picture("beer_draft", "beer", ("разлив", "draft", "кружка", "кега")),
    _Picture("energy", "soft", ("red bull", "adrenalin", "flash", "energy")),
    _Picture("water", "soft", ("bonaqua", "chortoq", "borjomi", "боржоми", "sairme", "вода", "мож таба")),
    _Picture("juice", "soft", (
        "сок", "sok", "cappy", "bliss", "gardi", "dena", "pulpy", "sochnaya", "компот", "reo",
        "нектар",
    )),
    _Picture("can", "soft", ("ж/б", "бан", "ban", "банк")),
    _Picture("hookah", "tobacco", ("кальян",)),
    _Picture("ice", "spice", ("лёд", "лед"), home="bar"),
    # supplies
    _Picture("napkins", "packaging", ("салфетк", "сих", "зубочист")),
    _Picture("foil", "packaging", ("фольга", "стрейч")),
    _Picture("bag", "packaging", ("пакет", "мешки", "кутан")),
    # vegetables
    _Picture("tomato", "veg", ("помидор", "черри", "томат")),
    _Picture("cucumber", "veg", ("огурц", "огурец", "корнишон")),
    _Picture("potato", "veg", ("картофель", "картошка", "фри")),
    _Picture("onion", "veg", ("лук", "пиёз", "шалот")),
    _Picture("garlic", "veg", ("чеснок", "черемша")),
    _Picture("carrot", "veg", ("морковь", "морков", "сабзи")),
    _Picture("pepper", "veg", ("перец", "чили", "болгар", "халапеньо")),
    _Picture("eggplant", "veg", ("баклажан",)),
    _Picture("mushroom", "veg", ("шампиньон", "вешенки", "гриб")),
    _Picture("olives", "veg", ("оливки", "маслины")),
    _Picture("corn", "veg", ("кукуруза",)),
    _Picture("greens", "veg", (
        "зелень", "кинза", "укроп", "райхон", "мята", "петрушка", "шпинат", "рукола", "салат",
        "шавел", "кудряшка", "микрозелин", "сельдерей", "айсберг", "лолло", "базилик", "щавел",
    )),
    # fruit
    _Picture("lemon", "fruit", ("лимон", "лайм")),
    _Picture("orange", "fruit", ("апельсин", "мандарин", "манадарин", "грейпфрут", "хурма")),
    _Picture("banana", "fruit", ("банан",)),
    _Picture("berries", "fruit", (
        "клубник", "малин", "ежевика", "голубика", "смародина", "вишня", "черешня", "гилос",
        "виноград", "майиз", "физалист", "тут",
    )),
    _Picture("melon", "fruit", ("арбуз", "дыня")),
    _Picture("nuts", "fruit", (
        "орех", "бодом", "писта", "фисташ", "орешк", "миндал", "кешью", "арахис", "семечки",
        "кунжут", "фундук",
    )),
    # dairy, eggs
    _Picture("cheese", "dairy", ("сыр", "кремчиз", "курут", "эрмак", "моцарел", "пармезан")),
    _Picture("butter", "dairy", ("масло слив", "маргарин", "сливочное масло")),
    _Picture("egg", "meat", ("яйцо", "яйца", "тухум"), home="kitchen"),
    # grains, bread
    _Picture("flour", "bread", ("мука", "крахмал", "панировка", "сухари", "дрожж")),
    _Picture("rice", "bread", (
        "рис", "крупа", "гречка", "перловка", "мош", "ярма", "горох", "чечевица", "манная",
        "нут", "фасоль",
    )),
    _Picture("pasta", "bread", ("макарон", "лапша", "спагетти", "манпар", "роллтон")),
    # spices, sauces, drinks
    _Picture("sauce", "spice", (
        "соус", "кетчуп", "майонез", "горчица", "аджика", "уксус", "бальзамик", "соя",
        "томатная паста",
    )),
    _Picture("oil", "spice", ("масло", "ёг", "фритюр")),
    _Picture("coffee", "spice", ("кофе", "coffee", "какао")),
    _Picture("tea", "spice", ("чай", "tea", "каркаде")),
    # sweets
    _Picture("ice_cream", "sweets", ("мороженое",)),
    _Picture("milk", "sweets", ("сгущ",)),
    _Picture("sugar", "sweets", ("сахар", "рафинад", "пудра")),
    _Picture("honey", "sweets", ("мёд", "мед ", "асал", "сироп", "топинг", "джем")),
    _Picture("chocolate", "sweets", ("шоколад", "alpen gold", "maxfun", "maks fun", "millennium", "чокотелла")),
    # meat, fish
    _Picture("chicken", "meat", (
        "курица", "куриное", "куриный", "бройлер", "грудка", "крылышки", "голень", "цыплёнок",
        "цыпленок", "жужа", "окорочок",
    )),
    _Picture("sausage", "meat", ("колбас", "казы", "сосиск", "сардельк", "хот-дог")),
    _Picture("ribs", "meat", ("рёбр", "ребр", "каре", "корейка", "баран", "кости", "бт)")),
    _Picture("plate", "staff", ("лаган", "блюдо")),
)

CATEGORY_HOME: dict[str, str | None] = {category.key: category.home for category in (*_CATEGORIES, _OTHER, _BAR)}
PICTURE_TYPES: tuple[str, ...] = tuple(
    dict.fromkeys(
        [*(picture.image for picture in _PICTURES), *(category.image for category in (*_CATEGORIES, _OTHER, _BAR))]
    )
)


def _has_word(text: str, word: str) -> bool:
    """True when ``word`` starts a word in ``text`` («жир» is not found in «анжир»)."""
    start = text.find(word)
    while start != -1:
        if start == 0 or not text[start - 1].isalpha():
            return True
        start = text.find(word, start + 1)
    return False


def _category(text: str, unit: str | None) -> _Category:
    for category in _CATEGORIES:
        if any(_has_word(text, word) for word in category.words):
            return category
    if unit in {"шт", None} and text[:1].isascii() and text[:1].isalpha():
        return _BAR
    return _OTHER


def _picture(text: str, category: _Category) -> _Picture | None:
    own = [picture for picture in _PICTURES if picture.category == category.key]
    others = [] if category.key not in _CROSS_CATEGORIES else [
        picture for picture in _PICTURES if picture.category != category.key
    ]
    for picture in (*own, *others):
        if any(_has_word(text, word) for word in picture.words):
            return picture
    return None


def product_icon(name: str, unit: str | None = None) -> ProductIcon:
    text = name.lower()
    category = _category(text, unit)
    picture = _picture(text, category)
    image = picture.image if picture is not None else category.image
    home = category.home
    if picture is not None and picture.home is not None and picture.category == category.key:
        home = picture.home
    return ProductIcon(category.key, category.emoji, image, home)


def product_home_warehouse(name: str, unit: str | None = None, warehouse_slug: str | None = None) -> str | None:
    """The warehouse a product belongs to: its own slug if set, else guessed from the name.

    Used only to order and browse products. ``None`` means "no home": the product
    is listed at the end of every warehouse's list.
    """
    if warehouse_slug:
        return warehouse_slug
    return product_icon(name, unit).home
