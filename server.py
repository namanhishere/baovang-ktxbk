import os
import json
import requests
import pytesseract
from PIL import Image
import io
import html
import threading
import pytz
from http.server import BaseHTTPRequestHandler, HTTPServer
from dotenv import load_dotenv
from datetime import datetime, date, timedelta

def get_client_ip(request_headers, default_ip):
    # cloudflare
    ip = request_headers.get("CF-Connecting-IP")
    if ip:
        return ip.strip()

    # nginx
    xff = request_headers.get("X-Forwarded-For")
    if xff:
        return xff.split(',')[0].strip()

    #fallback
    return default_ip

# pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
class RateLimiter:
    def __init__(self, ip_limit, username_limit):
        self.ip_limit = ip_limit
        self.username_limit = username_limit
        self.lock = threading.Lock() #OS br br
        self.data = {"ips": {}, "usernames": {}}
        self.timezone = pytz.timezone('Asia/Ho_Chi_Minh')

    def _get_current_date_str(self):
        return datetime.now(self.timezone).strftime('%Y-%m-%d')

    def _cleanup_old_data(self, current_date_str):
        for key in list(self.data["ips"]):
            if key != current_date_str:
                del self.data["ips"][key]
        for key in list(self.data["usernames"]):
            if key != current_date_str:
                del self.data["usernames"][key]

    def check_and_increment(self, ip_address, username):
        with self.lock:
            today_str = self._get_current_date_str()

            self._cleanup_old_data(today_str)
            if today_str not in self.data["ips"]:
                self.data["ips"][today_str] = {}
            if today_str not in self.data["usernames"]:
                self.data["usernames"][today_str] = {}

            #check ip
            ip_count = self.data["ips"][today_str].get(ip_address, 0)
            if ip_count >= self.ip_limit:
                message = f"IP đã bị giới hạn Rate Limit"
                print(f"RATE LIMIT: IP {ip_address} blocked. {message}")
                return False, message

            # check username
            username_count = self.data["usernames"][today_str].get(username, 0)
            if username_count >= self.username_limit:
                message = f"Username đã bị giới hạn Rate Limit."
                print(f"RATE LIMIT: Username '{username}' blocked. {message}")
                return False, message
            
            # if ok
            self.data["ips"][today_str][ip_address] = ip_count + 1
            self.data["usernames"][today_str][username] = username_count + 1
            print(f"RATE LIMIT: IP {ip_address} (count={ip_count+1}), User '{username}' (count={username_count+1})")
            
            return True, "OK"

#init rate limit
RATE_LIMITER = RateLimiter(ip_limit=5, username_limit=2)

def get_last_day_of_next_month(today_date):
    first_day_of_this_month = today_date.replace(day=1)
    a_day_in_next_month = first_day_of_this_month + timedelta(days=32)
    first_day_of_next_month = a_day_in_next_month.replace(day=1)
    a_day_in_month_after_next = first_day_of_next_month + timedelta(days=32)
    first_day_of_month_after_next = a_day_in_month_after_next.replace(day=1)
    return first_day_of_month_after_next - timedelta(days=1)

def validate_dates(from_date_str, to_date_str):
    try:
        from_date = datetime.strptime(from_date_str, '%d/%m/%Y').date()
        to_date = datetime.strptime(to_date_str, '%d/%m/%Y').date()
    except ValueError:
        return False, "Định dạng ngày tháng phải là DD/MM/YYYY."

    if to_date < from_date:
        return False, "Ngày kết thúc không được trước ngày bắt đầu."

    # Lấy ngày hiện tại theo múi giờ UTC+7
    today_utc7 = datetime.now(pytz.timezone('Asia/Ho_Chi_Minh')).date()
    
    allowed_from_date = today_utc7 - timedelta(days=1)
    if from_date < allowed_from_date:
        return False, "Chỉ được báo vắng chậm nhất 1 ngày."

    last_day_next_month = get_last_day_of_next_month(today_utc7)
    if to_date > last_day_next_month:
        return False, "Chỉ được báo vắng trước tối đa tới cuối tháng sau."

    return True, None

#this is the main function
def process_absentee_request(username, password, from_date, to_date, reason):
    session = requests.Session()
    login_success = False
    
    for attempt in range(3):
        print(f"Login attempt #{attempt + 1}")
        try:
            image_req = session.get("http://sv.ktxbk.vn/Default/GetCaptchaImage")
            image_data = image_req.content
            image = Image.open(io.BytesIO(image_data))
            captcha_text = pytesseract.image_to_string(image).strip()
            
            if not captcha_text or len(captcha_text) < 4:
                print(f"Lỗi capcha: '{captcha_text}'")
                continue

            print(f"Capcha thành công: {captcha_text}")

            login_data = {'IdCardNumber': username, 'PIN': password, 'Captcha': captcha_text}
            login_req = session.post("http://sv.ktxbk.vn/Default/StudentInfoDetails", data=login_data)

            if "Chưa nhập captcha" in login_req.text:
                print("Nhận diện CAPTCHA không thành công.")
                continue
            if "Thông tin đăng nhập sai" in login_req.text:
                print("Thông tin đăng nhập không chính xác. Username: {}, Password: {}".format(username, password))
                return False, "Thông tin đăng nhập không chính xác."
            
            if "Thông tin đăng nhập sai" not in login_req.text:
                print("Đăng nhập thành công.")
                login_success = True
                break
            else:
                print("Đăng nhập thất bại: Sai thông tin đăng nhập.")
        except requests.exceptions.RequestException as e:
            print(f"An error occurred during login attempt: {e}")
            import time
            time.sleep(1)

    if not login_success:
        return False, "Đăng nhập thất bại."

    try:
        popup_req = session.get("http://sv.ktxbk.vn/AbsenteeRegister/Create?IsPopup=True")
        if popup_req.status_code != 200:
            return False, "Failed to load the absentee registration form."
            
        token_split = popup_req.text.split('<input name="__RequestVerificationToken" type="hidden" value="')
        if len(token_split) < 2:
            return False, "Could not find the __RequestVerificationToken on the page."
        
        request_code = token_split[1].split('"')[0]
        
        register_data = {
            '__RequestVerificationToken': request_code,
            "FromDate": from_date, "ToDate": to_date,
            "Reason": reason, "Submit": "Save"
        }
        
        absentee_req = session.post("http://sv.ktxbk.vn/AbsenteeRegister/Create", data=register_data)
        
        if absentee_req.history and absentee_req.status_code == 200:
            return True, "Absentee request submitted successfully."
        else:
            if '<span class="field-validation-error help-inline"' in absentee_req.text:
                error_message_raw = absentee_req.text.split('<span class="field-validation-error help-inline"')[1].split('>')[1].split('</span')[0]
                decoded_message = html.unescape(error_message_raw).strip()
                return False, f"Server validation error: {decoded_message}"
            else:
                return False, "An unknown error occurred after submitting the form."
    except requests.exceptions.RequestException as e:
        return False, f"A network error occurred: {e}"
    except Exception as e:
        return False, f"An unexpected error occurred: {e}"


class APIHandler(BaseHTTPRequestHandler):
    def _send_response(self, status_code, data):
        self.send_response(status_code)
        self.send_header('Content-type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))
    
    def do_GET(self):
        with open("index.html", "rb") as f:  
                content = f.read()
        self.send_response(200)
        self.send_header("Content-type", "text/html")
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self):
        if self.path == '/api/baovang':
            try:
                content_length = int(self.headers['Content-Length'])
                post_data = self.rfile.read(content_length)
                body = json.loads(post_data)
            except (json.JSONDecodeError, TypeError, KeyError):
                self._send_response(400, {"success": False, "message": "Invalid JSON or missing Content-Length header.", "error": True})
                return


            required_params = ['username', 'password', 'fromdate', 'todate']
            if not all(param in body for param in required_params):
                self._send_response(400, {"success": False, "message": f"Missing required parameters. Required: {required_params}", "error": True})
                return

            username = body['username']

            #IP extract for proxy
            ip_address = self.client_address[0]
            ip_address = get_client_ip(self.headers, ip_address)
            # ip_address = self.headers.get('X-Forwarded-For', self.client_address[0])
            # # if ',' in ip_address:
            # #     ip_address = ip_address.split(',')[0].strip()
            print(f"Client IP: {ip_address}, Username: {username}")
            
            is_allowed, message = RATE_LIMITER.check_and_increment(ip_address, username)
            if not is_allowed:
                # HTTP 429 Too Many Requests là mã lỗi chuẩn cho rate limiting
                self._send_response(429, {"success": False, "message": message, "error": True})
                return

            # --- Các bước còn lại giữ nguyên ---
            password = body['password']
            from_date = body['fromdate']
            to_date = body['todate']
            reason = body.get('reason', '')
            should_validate = body.get('checkValidate', True)


            print(f"Received request from IP: {ip_address}, Username: {username}, From: {from_date}, To: {to_date}, Reason: {reason}, Validate: {should_validate}")

            if should_validate:
                is_valid, error_message = validate_dates(from_date, to_date)
                if not is_valid:
                    self._send_response(400, {"success": False, "message": error_message, "error": True})
                    return
            
            success, message = process_absentee_request(username, password, from_date, to_date, reason)
            
            if success:
                self._send_response(200, {"success": True, "message": message})
            else:
                status_code = 401 if "Login failed" in message else 409 if "Duplicate" in message or "trùng ngày" in message else 400 if "validation error" in message else 500
                self._send_response(status_code, {"success": False, "message": message,"error": True})
        else:
            self._send_response(404, {"success": False, "message": "Endpoint not found.", "error": True})

def run_server(server_class=HTTPServer, handler_class=APIHandler, port=8000):
    server_address = ('', port)
    httpd = server_class(server_address, handler_class)
    print(f"Starting httpd server on port {port}...")
    print(f"Send POST requests to http://localhost:{port}/api/baovang")
    httpd.serve_forever()

if __name__ == '__main__':
    load_dotenv()
    run_server()