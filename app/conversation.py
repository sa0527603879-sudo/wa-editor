"""Hebrew conversational layer for the editor bot. The bot answers in the same
chat: acknowledgements, progress, results, and accepts iterative instructions
on the last project — not a file-drop-only bot. All user-facing strings live
here so tone stays consistent and reviewable."""

ASK_INSTRUCTION = "קיבלתי את הסרטון. עכשיו שלח הקלטה או טקסט: מה לעשות איתו?"
ASK_VIDEO = "קודם שלח סרטון, ואחריו את ההוראה."
WORKING = "קיבלתי, מתחיל לעבוד. אעדכן אותך כשיש התקדמות."
PROGRESS_TRANSCRIBING = "שלב 1 מתוך 3: מתמלל את הדיבור..."
PROGRESS_EDITING = "שלב 2 מתוך 3: עורך לפי ההוראה שלך..."
PROGRESS_QC = "שלב 3 מתוך 3: בדיקת איכות אחרונה..."
DONE_CAPTION = "מוכן. אם משהו לא בדיוק, פשוט כתוב מה לשנות ואעשה גרסה חדשה של אותו סרטון."
QC_FAILED = "סיימתי, אבל הבדיקה האוטומטית מצאה בעיה ואני לא שולח תוצאה פגומה. הבעיות: {failures}. כתוב לי איך להמשיך או נסה הוראה אחרת."
FAILED = "משהו נכשל בעיבוד. השגיאה נשמרה לבדיקה, ואף קובץ שלך לא נמחק. אפשר לנסות שוב."
UNSUPPORTED = "עוד לא למדתי לעשות את זה לבד. כרגע אני יודע: חיתוך לאורך מבוקש (״תחתוך ל-20 שניות״), כתוביות בעברית, הוספת מוזיקה או עריכה בלעדיה. כתוב לי אחת מאלה או נסח מחדש."
REVISION_START = "עובד על גרסה חדשה של אותו סרטון לפי ההוראה החדשה."
NO_PROJECT_FOR_REVISION = "אין לי סרטון קודם לתקן. שלח סרטון חדש עם ההוראה."
HELP = ("אני העורך האישי שלך. שולחים סרטון (עדיף כקובץ לשמירת איכות), אחריו הקלטה "
        "או טקסט עם ההוראה, ואני מחזיר עריכה עם כתוביות, מוזיקה ואפקטים. אחרי "
        "התוצאה אפשר לכתוב תיקונים באותה שיחה ואצור גרסה חדשה.")
