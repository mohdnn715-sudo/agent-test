import os
import time
import smtplib
from email.message import EmailMessage
from dotenv import load_dotenv

load_dotenv()


def send_leads_email(
    excel_path: str = "Sales_Leads.xlsx",
    summary_text: str = "",
    recipients: list[str] | str | None = None,
    subject: str | None = None,
) -> bool:
    smtp_server = os.getenv("SMTP_SERVER", "smtp.gmail.com").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "587").strip())
    sender = (os.getenv("EMAIL_SENDER") or "").strip()
    password = (os.getenv("EMAIL_APP_PASSWORD") or "").strip().replace(" ", "")

    if isinstance(recipients, list):
        target_list = [r.strip() for r in recipients if r and r.strip()]
    elif isinstance(recipients, str) and recipients.strip():
        target_list = [r.strip() for r in recipients.replace("،", ",").split(",") if r.strip()]
    else:
        fallback = (os.getenv("EMAIL_RECEIVER") or "").strip()
        target_list = [r.strip() for r in fallback.replace("،", ",").split(",") if r.strip()]

    if not all([sender, password]) or not target_list:
        print("تنبيه: لم يتم إرسال الإيميل لأن بيانات SMTP أو البريد المستلم غير مكتملة.")
        return False

    msg = EmailMessage()
    msg["Subject"] = subject or "تقرير الفرص والمشاريع الجديدة (Leads Agent)"
    msg["From"] = sender
    msg["To"] = ", ".join(target_list)

    body = summary_text.strip() or "تم تنفيذ مهمة رصد الفرص الجديدة بنجاح. تجد ملف النتائج مرفقاً."
    msg.set_content(body)

    if excel_path and os.path.exists(excel_path):
        with open(excel_path, "rb") as f:
            file_data = f.read()
        msg.add_attachment(
            file_data,
            maintype="application",
            subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename=os.path.basename(excel_path),
        )

    max_retries = 3
    for attempt in range(1, max_retries + 1):
        try:
            if smtp_port == 465:
                with smtplib.SMTP_SSL(smtp_server, smtp_port, timeout=30) as server:
                    server.ehlo()
                    server.login(sender, password)
                    server.send_message(msg)
            else:
                with smtplib.SMTP(smtp_server, smtp_port, timeout=30) as server:
                    server.ehlo()
                    server.starttls()
                    server.ehlo()
                    server.login(sender, password)
                    server.send_message(msg)

            print(f"تم إرسال تقرير الفرص وملف Excel بنجاح إلى: {', '.join(target_list)}")
            return True

        except (smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError, TimeoutError) as e:
            print(f"محاولة {attempt}/{max_retries} فشلت بسبب انقطاع الاتصال بخادم البريد: {e}")
            if attempt < max_retries:
                time.sleep(3)
            else:
                print("تعذر إرسال الإيميل بعد عدة محاولات، لكن ملف النتائج محفوظ محلياً.")
                return False
        except smtplib.SMTPAuthenticationError as e:
            print(f"خطأ في مصادقة البريد (تحقق من EMAIL_SENDER و EMAIL_APP_PASSWORD في .env): {e}")
            return False

    return False