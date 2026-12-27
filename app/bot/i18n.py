from __future__ import annotations

from typing import Any

SUPPORTED_LANGUAGES = {"uz", "ru", "en"}


TRANSLATIONS: dict[str, dict[str, str]] = {
    "choose_language": {
        "uz": "Iltimos, xizmat tilini tanlang.",
        "ru": "Пожалуйста, выберите язык интерфейса.",
        "en": "Please select your interface language.",
    },
    "phone_request": {
        "uz": "Davom etish uchun telefon raqamingizni yuboring.",
        "ru": "Для продолжения отправьте свой номер телефона.",
        "en": "Please share your phone number to continue.",
    },
    "share_phone": {
        "uz": "Telefon raqamini yuborish",
        "ru": "Отправить номер телефона",
        "en": "Share phone number",
    },
    "share_own_phone": {
        "uz": "Faqat o'zingizning telefon raqamingizni yuboring.",
        "ru": "Пожалуйста, отправьте только свой номер телефона.",
        "en": "Please share only your own phone number.",
    },
    "phone_saved": {
        "uz": "Telefon raqamingiz saqlandi.",
        "ru": "Ваш номер телефона сохранен.",
        "en": "Your phone number has been saved.",
    },
    "language_saved": {
        "uz": "Til muvaffaqiyatli saqlandi.",
        "ru": "Язык успешно сохранен.",
        "en": "Language saved successfully.",
    },
    "main_menu": {
        "uz": "Asosiy menyu. Amalni tanlang:",
        "ru": "Главное меню. Выберите действие:",
        "en": "Main menu. Choose an action:",
    },
    "start_prompt": {
        "uz": "Davom etish uchun Boshlash tugmasini bosing.",
        "ru": "Для продолжения нажмите кнопку «Запуск».",
        "en": "Press Start to continue.",
    },
    "start_button": {
        "uz": "Boshlash",
        "ru": "Запуск",
        "en": "Start",
    },
    "arrival": {
        "uz": "Qabul (Приход)",
        "ru": "Приход",
        "en": "Arrival",
    },
    "act_razbora": {
        "uz": "Ajratish akti (Акт разбора)",
        "ru": "Акт разбора",
        "en": "Act razbora",
    },
    "act_spisaniya": {
        "uz": "Hisobdan chiqarish (Акт списания)",
        "ru": "Акт списания",
        "en": "Write-off (Акт списания)",
    },
    "act_spisaniya_quantity_prompt_unit": {
        "uz": "Miqdorini kiriting ({unit}). Namuna: {example}",
        "ru": "Введите количество ({unit}). Пример: {example}",
        "en": "Enter quantity ({unit}). Example: {example}",
    },
    "act_spisaniya_photo_prompt": {
        "uz": "Yaroqsiz mahsulot rasmini yuboring. Kamida 1 ta rasm majburiy. Yuklab bo'lgach tugmani bosing.",
        "ru": "Отправьте фото списываемого товара. Минимум 1 фото обязательно. После загрузки нажмите завершить.",
        "en": "Upload photos of the written-off product. At least 1 photo is required. Press finish after uploading.",
    },
    "act_spisaniya_reason_prompt": {
        "uz": "Hisobdan chiqarish sababini yozing (500 belgigacha) yoki o'tkazib yuboring.",
        "ru": "Напишите причину списания (до 500 символов) или пропустите шаг.",
        "en": "Enter the write-off reason (up to 500 characters) or skip this step.",
    },
    "change_language": {
        "uz": "Tilni o‘zgartirish",
        "ru": "Сменить язык",
        "en": "Change language",
    },
    "select_branch": {
        "uz": "Filialni tanlang:",
        "ru": "Выберите филиал:",
        "en": "Select a branch:",
    },
    "select_warehouse": {
        "uz": "Omborni tanlang:",
        "ru": "Выберите склад:",
        "en": "Select a warehouse:",
    },
    "no_active_warehouses": {
        "uz": "Hozircha faol omborlar mavjud emas.",
        "ru": "Сейчас нет активных складов.",
        "en": "There are no active warehouses right now.",
    },
    "product_name_prompt": {
        "uz": "Mahsulot nomini kiriting:",
        "ru": "Введите название товара:",
        "en": "Enter product name:",
    },
    "quantity_prompt": {
        "uz": "Miqdorini kiriting:",
        "ru": "Введите количество:",
        "en": "Enter quantity:",
    },
    "unit_price_prompt": {
        "uz": "Narxini kiriting (1 kg yoki 1 dona uchun). Namuna: 140 000",
        "ru": "Введите цену (за 1 кг или 1 штуку). Пример: 140 000",
        "en": "Enter the price (per 1 kg or 1 piece). Example: 140 000",
    },
    "quantity_numeric_invalid": {
        "uz": "Faqat son kiriting. Namuna: 7, 7.5 yoki 1 000",
        "ru": "Введите только число. Пример: 7, 7.5 или 1 000",
        "en": "Enter numbers only. Example: 7, 7.5, or 1 000",
    },
    "unit_price_numeric_invalid": {
        "uz": "Narx uchun faqat son kiriting. Namuna: 8 000 yoki 140 000.5",
        "ru": "Введите для цены только число. Пример: 8 000 или 140 000.5",
        "en": "Enter numbers only for price. Example: 8 000 or 140 000.5",
    },
    "arrival_items_prompt": {
        "uz": "Kiritilgan mahsulotlar:\n{items}\n\nYana mahsulot qo'shasizmi yoki davom etasizmi?",
        "ru": "Добавленные товары:\n{items}\n\nДобавить еще товар или продолжить?",
        "en": "Added products:\n{items}\n\nDo you want to add another product or continue?",
    },
    "act_razbora_product_prompt": {
        "uz": "Asosiy mahsulot nomini kiriting. Namuna: Qo'y go'shti",
        "ru": "Введите основной продукт. Пример: Qo'y go'shti",
        "en": "Enter the main product. Example: Qo'y go'shti",
    },
    "act_razbora_total_quantity_prompt": {
        "uz": "Jami kg ni kiriting. Namuna: 100",
        "ru": "Введите общий вес в кг. Пример: 100",
        "en": "Enter total kg. Example: 100",
    },
    "act_razbora_nomenclature_name_prompt": {
        "uz": "Nomenklatura nomini kiriting. Namuna: Qiyma uchun",
        "ru": "Введите номенклатуру. Пример: Qiyma uchun",
        "en": "Enter nomenclature name. Example: Qiyma uchun",
    },
    "act_razbora_nomenclature_quantity_prompt": {
        "uz": "Ushbu nomenklatura uchun kg ni kiriting. Namuna: 20",
        "ru": "Введите кг для этой номенклатуры. Пример: 20",
        "en": "Enter kg for this nomenclature. Example: 20",
    },
    "act_razbora_no_nomenclature": {
        "uz": "Hali nomenklatura kiritilmagan.",
        "ru": "Номенклатура пока не добавлена.",
        "en": "No nomenclature has been added yet.",
    },
    "act_razbora_items_prompt": {
        "uz": "Asosiy mahsulot: {product}\nJami: {quantity} kg\n\nNomenklatura:\n{items}\n\nNomenklatura qo‘shasizmi yoki yakunlaysizmi?",
        "ru": "Основной продукт: {product}\nИтого: {quantity} кг\n\nНоменклатура:\n{items}\n\nДобавить номенклатуру или завершить?",
        "en": "Main product: {product}\nTotal: {quantity} kg\n\nNomenclature:\n{items}\n\nAdd nomenclature or finish?",
    },
    "act_razbora_add_nomenclature": {
        "uz": "Nomenklatura qo‘shish",
        "ru": "Добавить номенклатуру",
        "en": "Add nomenclature",
    },
    "act_razbora_add_more": {
        "uz": "Yana qo‘shish",
        "ru": "Добавить еще",
        "en": "Add another",
    },
    "act_razbora_finish": {
        "uz": "Yakunlash",
        "ru": "Завершить",
        "en": "Finish",
    },
    "act_razbora_quantity_exceeded": {
        "uz": "Nomenklatura jami asosiy {total} kg dan oshmasligi kerak.",
        "ru": "Сумма номенклатуры не должна превышать общий вес {total} кг.",
        "en": "Nomenclature total must not exceed the main total of {total} kg.",
    },
    "arrival_add_more": {
        "uz": "Yana qo'shish",
        "ru": "Добавить еще",
        "en": "Add another",
    },
    "arrival_continue": {
        "uz": "Davom etish",
        "ru": "Продолжить",
        "en": "Continue",
    },
    "arrival_photo_prompt": {
        "uz": "Nakladnoy rasmlarini yuboring. Kamida 1 ta rasm majburiy. Yuklab bo'lgach tugmani bosing.",
        "ru": "Отправьте фото накладной. Минимум 1 фото обязательно. После загрузки нажмите завершить.",
        "en": "Upload invoice photos. At least 1 photo is required. Press finish after uploading.",
    },
    "arrival_photo_done": {
        "uz": "Yuklangan rasmlar soni: {count}",
        "ru": "Загружено фото: {count}",
        "en": "Uploaded photos: {count}",
    },
    "arrival_no_photo": {
        "uz": "Nakladnoy mavjud emas",
        "ru": "Накладной нет",
        "en": "No invoice photo",
    },
    "finish_upload": {
        "uz": "Yuklashni tugatish",
        "ru": "Завершить загрузку",
        "en": "Finish upload",
    },
    "manual_text_prompt": {
        "uz": "Qo'shimcha ma'lumot yoki invoice tafsilotlarini matn ko'rinishida yozing.",
        "ru": "Введите дополнительную информацию или детали накладной вручную.",
        "en": "Enter additional information or invoice details manually.",
    },
    "supplier_prompt_catalog": {
        "uz": "Yetkazib beruvchini tanlang yoki nomini yozing:",
        "ru": "Выберите поставщика или напишите его название:",
        "en": "Choose a supplier or type its name:",
    },
    "supplier_search_button": {
        "uz": "🔎 Yetkazib beruvchini qidirish",
        "ru": "🔎 Найти поставщика",
        "en": "🔎 Find supplier",
    },
    "supplier_not_found_suggest": {
        "uz": "❗ «{text}» yetkazib beruvchilar ro'yxatida yo'q. Shuni nazarda tutdingizmi?",
        "ru": "❗ Поставщика «{text}» нет в списке. Вы имеете в виду:",
        "en": "❗ «{text}» is not in the supplier list. Did you mean:",
    },
    "supplier_not_found_no_suggestions": {
        "uz": "❗ «{text}» yetkazib beruvchilar ro'yxatida yo'q. Qidiruv orqali toping yoki qayta yozing.",
        "ru": "❗ Поставщика «{text}» нет в списке. Найдите его через поиск или напишите заново.",
        "en": "❗ «{text}» is not in the supplier list. Find it with the search or type it again.",
    },
    "supplier_catalog_unavailable": {
        "uz": "❗ Yetkazib beruvchilar ro'yxati hozircha mavjud emas. Administratorga murojaat qiling.",
        "ru": "❗ Список поставщиков пока недоступен. Обратитесь к администратору.",
        "en": "❗ The supplier list is not available yet. Please contact the administrator.",
    },
    "supplier_picked": {
        "uz": "✅ {name}",
        "ru": "✅ {name}",
        "en": "✅ {name}",
    },
    "date_prompt": {
        "uz": "📅 Sanani tanlang yoki yozing.\nNamuna: 09.12 yoki 09.12.2026",
        "ru": "📅 Выберите дату или напишите.\nПример: 09.12 или 09.12.2026",
        "en": "📅 Pick the date or type it.\nExample: 09.12 or 09.12.2026",
    },
    "date_today": {"uz": "Bugun", "ru": "Сегодня", "en": "Today"},
    "date_yesterday": {"uz": "Kecha", "ru": "Вчера", "en": "Yesterday"},
    "date_day_before": {"uz": "Oldingi kun", "ru": "Позавчера", "en": "Day before"},
    "date_calendar": {"uz": "📆 Sana tanlash", "ru": "📆 Выбрать дату", "en": "📆 Pick a date"},
    "date_months": {
        "uz": "Yanvar,Fevral,Mart,Aprel,May,Iyun,Iyul,Avgust,Sentabr,Oktabr,Noyabr,Dekabr",
        "ru": "Январь,Февраль,Март,Апрель,Май,Июнь,Июль,Август,Сентябрь,Октябрь,Ноябрь,Декабрь",
        "en": "January,February,March,April,May,June,July,August,September,October,November,December",
    },
    "date_weekdays": {"uz": "Du,Se,Ch,Pa,Ju,Sh,Ya", "ru": "Пн,Вт,Ср,Чт,Пт,Сб,Вс", "en": "Mo,Tu,We,Th,Fr,Sa,Su"},
    "date_future": {
        "uz": "Bu sana hali kelmagan. Bugungi yoki o'tgan sanani kiriting.",
        "ru": "Эта дата ещё не наступила. Укажите сегодняшнюю или прошедшую дату.",
        "en": "That date is in the future. Enter today or a past date.",
    },
    "date_too_old": {
        "uz": "Sana juda eski ko'rinadi. Masalan, bugun: {today}",
        "ru": "Дата выглядит слишком старой. Например, сегодня: {today}",
        "en": "That date looks too old. For example, today is {today}",
    },
    "arrival_comment_prompt": {
        "uz": "Izoh yozing yoki o'tkazib yuboring.",
        "ru": "Введите комментарий или пропустите шаг.",
        "en": "Enter comment or skip this step.",
    },
    "skip_optional": {
        "uz": "O'tkazib yuborish",
        "ru": "Пропустить",
        "en": "Skip",
    },
    "date_invalid": {
        "uz": "Sanani tushunmadim.",
        "ru": "Не удалось понять дату.",
        "en": "Couldn't read that date.",
    },
    "skip_photos": {
        "uz": "Rasmsiz davom etish",
        "ru": "Пропустить фото",
        "en": "Skip photos",
    },
    "request_success": {
        "uz": "So'rov qabul qilindi va guruhga yuborildi. ID: {request_id}",
        "ru": "Заявка сохранена и отправлена в группу. ID: {request_id}",
        "en": "Request saved and sent to the group. ID: {request_id}",
    },
    "request_saved_but_not_sent": {
        "uz": "So'rov saqlandi, lekin guruhga yuborilmadi. ID: {request_id}. Administratorga xabar berildi.",
        "ru": "Заявка сохранена, но не отправлена в группу. ID: {request_id}. Администратор уведомлен.",
        "en": "Request saved, but delivery to the group failed. ID: {request_id}. Administrator was notified.",
    },
    "upload_photo_or_finish": {
        "uz": "Avval kamida 1 ta rasm yuboring, keyin tugatish tugmasini bosing.",
        "ru": "Сначала загрузите хотя бы 1 фото, затем нажмите завершить.",
        "en": "Upload at least 1 photo first, then press finish.",
    },
    "photo_required_error": {
        "uz": "Bu operatsiya uchun rasm majburiy. Kamida 1 ta rasm yuboring.",
        "ru": "Для этой операции фото обязательно. Загрузите хотя бы 1 фото.",
        "en": "A photo is required for this operation. Upload at least 1 photo.",
    },
    "safe_error": {
        "uz": "Server xatosi yuz berdi. Iltimos, keyinroq urinib ko'ring.",
        "ru": "Произошла серверная ошибка. Попробуйте позже.",
        "en": "A server error occurred. Please try again later.",
    },
    "cancel": {
        "uz": "Bekor qilish",
        "ru": "Отмена",
        "en": "Cancel",
    },
    "cancelled": {
        "uz": "Amal bekor qilindi.",
        "ru": "Операция отменена.",
        "en": "Operation cancelled.",
    },
    "back": {
        "uz": "⬅️ Orqaga",
        "ru": "⬅️ Назад",
        "en": "⬅️ Back",
    },
    "use_buttons": {
        "uz": "Iltimos, tugmalardan foydalaning.",
        "ru": "Пожалуйста, используйте кнопки.",
        "en": "Please use the buttons.",
    },
    "setgroup_usage": {
        "uz": "Guruhda /setgroup bar, /setgroup kitchen, /setgroup supplies, /setgroup meat, /setgroup aktrazbora yoki /setgroup aktspisaniya ko'rinishida yuboring. Filial oshxonasi uchun: /setgroup kitchen geofizika (gijduvon, severniy, mk5).",
        "ru": "В группе отправьте /setgroup bar, /setgroup kitchen, /setgroup supplies, /setgroup meat, /setgroup aktrazbora или /setgroup aktspisaniya. Для кухни филиала: /setgroup kitchen geofizika (gijduvon, severniy, mk5).",
        "en": "In the group send /setgroup bar, /setgroup kitchen, /setgroup supplies, /setgroup meat, /setgroup aktrazbora or /setgroup aktspisaniya. For a branch kitchen: /setgroup kitchen geofizika (gijduvon, severniy, mk5).",
    },
    "setgroup_group_only": {
        "uz": "Bu buyruq faqat guruh ichida ishlaydi.",
        "ru": "Эта команда работает только внутри группы.",
        "en": "This command works only inside a group.",
    },
    "setgroup_admin_only": {
        "uz": "Bu buyruqni faqat guruh admini ishlata oladi.",
        "ru": "Эту команду может использовать только администратор группы.",
        "en": "Only a group admin can use this command.",
    },
    "setgroup_unknown_warehouse": {
        "uz": "Noto'g'ri guruh turi. Ruxsat etilgan qiymatlar: bar, kitchen, supplies, meat, aktrazbora, aktspisaniya.",
        "ru": "Неверный тип группы. Допустимые значения: bar, kitchen, supplies, meat, aktrazbora, aktspisaniya.",
        "en": "Unknown group type. Allowed values: bar, kitchen, supplies, meat, aktrazbora, aktspisaniya.",
    },
    "product_search_button": {
        "uz": "🔎 Mahsulotni qidirish",
        "ru": "🔎 Найти товар",
        "en": "🔎 Search product",
    },
    "product_search_hint": {
        "uz": "Nomini yozing yoki «🔎 Mahsulotni qidirish» tugmasini bosib, ro'yxatdan tanlang.",
        "ru": "Напишите название или нажмите «🔎 Найти товар» и выберите из списка.",
        "en": "Type the name or tap «🔎 Search product» and pick it from the list.",
    },
    "product_not_found_suggest": {
        "uz": "❗ «{text}» bizda yo'q. Shuni nazarda tutdingizmi?",
        "ru": "❗ «{text}» у нас нет. Вы имеете в виду:",
        "en": "❗ We don't have «{text}». Did you mean:",
    },
    "product_not_found_no_suggestions": {
        "uz": "❗ «{text}» ro'yxatda topilmadi. Nomini tekshiring yoki qidiruvdan foydalaning.",
        "ru": "❗ «{text}» нет в списке товаров. Проверьте название или воспользуйтесь поиском.",
        "en": "❗ «{text}» is not in the product list. Check the name or use the search.",
    },
    "product_retype_button": {
        "uz": "✏️ Qayta yozish",
        "ru": "✏️ Ввести заново",
        "en": "✏️ Type again",
    },
    "product_catalog_unavailable": {
        "uz": "❗ Mahsulotlar ro'yxati hozircha mavjud emas. Administratorga murojaat qiling.",
        "ru": "❗ Список товаров пока недоступен. Обратитесь к администратору.",
        "en": "❗ The product list is not available yet. Please contact the administrator.",
    },
    "quantity_prompt_unit": {
        "uz": "Miqdorini kiriting ({unit}). Namuna: {example} yoki {example}*14000",
        "ru": "Введите количество ({unit}). Пример: {example} или {example}*14000",
        "en": "Enter quantity ({unit}). Example: {example} or {example}*14000",
    },
    "unit_price_prompt_unit": {
        "uz": "1 {unit} narxini kiriting. Namuna: 140 000",
        "ru": "Введите цену за 1 {unit}. Пример: 140 000",
        "en": "Enter the price per 1 {unit}. Example: 140 000",
    },
    "quantity_whole_only": {
        "uz": "Bu mahsulot {unit}da hisoblanadi, butun son kiriting. Namuna: 10",
        "ru": "Этот товар считается в {unit}, введите целое число. Пример: 10",
        "en": "This product is counted in {unit}, enter a whole number. Example: 10",
    },
    "product_picked_unit": {
        "uz": "✅ {name} · {unit}",
        "ru": "✅ {name} · {unit}",
        "en": "✅ {name} · {unit}",
    },
    "product_picked": {
        "uz": "✅ {name}",
        "ru": "✅ {name}",
        "en": "✅ {name}",
    },
    "product_search_no_results": {
        "uz": "Hech narsa topilmadi",
        "ru": "Ничего не найдено",
        "en": "Nothing found",
    },
    "product_search_start_first": {
        "uz": "Avval botda Prixod, Akt razbora yoki Akt spisaniya ni boshlang",
        "ru": "Сначала начните Приход, Акт разбора или Акт списания",
        "en": "Start an arrival, act razbora or write-off first",
    },
    "setgroup_success": {
        "uz": "\"{warehouse}\" skladi ushbu guruhga biriktirildi.",
        "ru": "Склад \"{warehouse}\" привязан к этой группе.",
        "en": "Warehouse \"{warehouse}\" has been linked to this group.",
    },
    "setgroup_operation_success": {
        "uz": "\"{operation}\" xabarlari ushbu guruhga biriktirildi.",
        "ru": "Отчеты \"{operation}\" привязаны к этой группе.",
        "en": "\"{operation}\" reports have been linked to this group.",
    },
    "setgroup_branch_success": {
        "uz": "\"{branch}\" filialining \"{warehouse}\" skladi ushbu guruhga biriktirildi.",
        "ru": "Склад \"{warehouse}\" филиала \"{branch}\" привязан к этой группе.",
        "en": "Warehouse \"{warehouse}\" of branch \"{branch}\" has been linked to this group.",
    },
    "setgroup_unknown_branch": {
        "uz": "Noto'g'ri filial. Filial guruhi faqat oshxona uchun: /setgroup kitchen geofizika, gijduvon, severniy yoki mk5.",
        "ru": "Неверный филиал. Группа филиала доступна только для кухни: /setgroup kitchen geofizika, gijduvon, severniy или mk5.",
        "en": "Unknown branch. Branch groups are only for the kitchen: /setgroup kitchen geofizika, gijduvon, severniy or mk5.",
    },
}


def t(key: str, lang: str, **kwargs: Any) -> str:
    selected = lang if lang in SUPPORTED_LANGUAGES else "uz"
    text = TRANSLATIONS.get(key, {}).get(selected) or TRANSLATIONS.get(key, {}).get("uz") or key
    if kwargs:
        return text.format(**kwargs)
    return text
