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
        file_size = os.path.getsize(excel_path)
        with open(excel_path, "rb") as f:
            file_data = f.read()
        msg.add_attachment(
            file_data,
            maintype="application",
            subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename=os.path.basename(excel_path),
        )
        print(f"تم إرفاق الملف: {excel_path} ({file_size} بايت)")
    else:
        print(f"تنبيه: ملف Excel غير موجود في المسار ({excel_path})، سيتم إرسال النص فقط.")

    max_retries = 3
    for attempt in range(1, max_retries + 1):
        try:
            if smtp_port == 465:
                with smtplib.SMTP_SSL(smtp_server, smtp_port, timeout=30) as server:
                    server.ehlo()
                    server.login(sender, password)
                    refused = server.send_message(msg)
            else:
                with smtplib.SMTP(smtp_server, smtp_port, timeout=30) as server:
                    server.ehlo()
                    server.starttls()
                    server.ehlo()
                    server.login(sender, password)
                    refused = server.send_message(msg)

            if refused:
                print(f"تحذير: تم رفض بعض المستلمين من الخادم: {refused}")
                return False

            print(
                f"تم إرسال تقرير الفرص وملف Excel بنجاح إلى: {', '.join(target_list)} "
                f"| من: {sender} | عبر: {smtp_server}:{smtp_port} | Message-ID: {msg.get('Message-ID')}"
            )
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
        except smtplib.SMTPException as e:
            print(f"خطأ SMTP أثناء الإرسال: {e}")
            return False
        except Exception as e:
            print(f"خطأ غير متوقع أثناء إرسال الإيميل: {type(e).__name__}: {e}")
            return False

    return False


if __name__ == "__main__":
    # اختبار مباشر للتأكد من الإرسال الفعلي
    test_excel = "test_leads.xlsx"
    if not os.path.exists(test_excel):
        with open(test_excel, "wb") as f:
            f.write(b"PK\x05\x06" + b"\x00" * 18)  # ملف ZIP/XLSX مبدئي بسيط للاختبار فقط

    ok = send_leads_email(
        excel_path=test_excel,
        summary_text="رسالة اختبار مباشرة من دالة send_leads_email للتحقق من وصول البريد.",
        recipients=os.getenv("EMAIL_RECEIVER") or os.getenv("EMAIL_SENDER"),
        subject="اختبار إرسال تقرير الفرص (Test)",
    )
    print("نتيجة الاختبار:", ok)
