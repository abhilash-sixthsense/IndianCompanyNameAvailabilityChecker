"""
Playwright script to search for company names on MCA portal
"""

import os
from collections.abc import Iterable
from datetime import datetime
from time import sleep
from typing import Optional

import cv2
import easyocr
import pytesseract
from PIL import Image
from playwright.sync_api import sync_playwright

# Try to import OCR and image processing libraries


def submit_search(page, company_name):
    # Navigate to the URL
    url = "https://www.mca.gov.in/content/mca/global/en/mca/fo-llp-services/company-llp-name-search.html"
    print(f"Navigating to {url}...")
    page.goto(url, wait_until="networkidle")

    # Wait for the page to load
    sleep(2)

    # Find and fill the search field with placeholder/guidance text "Enter company name"
    # Try to find by placeholder text first
    search_field = page.get_by_placeholder("Enter Company/LLP Name")

    if search_field.is_visible():
        print("Found search field with placeholder 'Enter company name'")
        search_field.fill(company_name)
        print(f"Typed '{company_name}' in the search field")
        # press enter to submit the search
        search_field.press("Enter")
        print("Submitted the search")
    else:
        # Alternative: Try to find by label or other means
        print("Placeholder not found, trying alternative selectors...")
        # You can add additional selector attempts here

    # Wait for CAPTCHA popup to appear
    sleep(3)


def preprocess_captcha_image(image_path):
    """
    Preprocess CAPTCHA image to improve OCR accuracy
    Saves intermediate images at each step in 'images' folder
    """

    try:
        # Create images directory if it doesn't exist
        images_dir = "images"
        if not os.path.exists(images_dir):
            os.makedirs(images_dir)
            print(f"✅ Created directory: {images_dir}")

        # Get base filename without extension
        base_filename = os.path.basename(image_path).replace(".png", "")

        # Read the image
        img = cv2.imread(image_path)

        # Convert to grayscale
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        gray_path = os.path.join(images_dir, f"{base_filename}_01_grayscale.png")
        cv2.imwrite(gray_path, gray)
        print(f"✅ Step 1 - Grayscale saved to: {gray_path}")

        # Apply CLAHE (Contrast Limited Adaptive Histogram Equalization)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)
        enhanced_path = os.path.join(images_dir, f"{base_filename}_02_enhanced.png")
        cv2.imwrite(enhanced_path, enhanced)
        print(f"✅ Step 2 - Enhanced saved to: {enhanced_path}")

        # Apply bilateral filter to reduce noise while keeping edges sharp
        denoised = cv2.bilateralFilter(enhanced, 9, 75, 75)
        denoised_path = os.path.join(images_dir, f"{base_filename}_03_denoised.png")
        cv2.imwrite(denoised_path, denoised)
        print(f"✅ Step 3 - Denoised saved to: {denoised_path}")

        # Increase contrast using morphological operations
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
        contrast = cv2.morphologyEx(denoised, cv2.MORPH_CLOSE, kernel)
        contrast_path = os.path.join(images_dir, f"{base_filename}_04_contrast.png")
        cv2.imwrite(contrast_path, contrast)
        print(f"✅ Step 4 - Contrast saved to: {contrast_path}")

        # Threshold to make text more distinct
        _, binary = cv2.threshold(contrast, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        binary_path = os.path.join(images_dir, f"{base_filename}_05_binary.png")
        cv2.imwrite(binary_path, binary)
        print(f"✅ Step 5 - Binary threshold saved to: {binary_path}")

        print(f"✅ Image preprocessing complete. All intermediate images saved to: {images_dir}/")
        return denoised_path
    except Exception as e:
        print(f"❌ Image preprocessing failed: {e}")
        return image_path


def extract_text_from_captcha(image_path):
    """
    Extract text from CAPTCHA image using available OCR libraries
    """
    easyocr_captcha_text = None

    # Preprocess image for better OCR accuracy
    processed_image_path = preprocess_captcha_image(image_path)

    print("🔍 Attempting to read CAPTCHA using EasyOCR...")

    reader = easyocr.Reader(["en"], gpu=False)
    results = reader.readtext(processed_image_path)
    easyocr_captcha_text = "".join([text[1] for text in results]).strip()
    print(f"✅ EasyOCR recognized CAPTCHA text: '{easyocr_captcha_text}'")
    print("🔍 Attempting to read CAPTCHA using Tesseract OCR...")

    img = Image.open(processed_image_path)
    pytesseract_captcha_text = pytesseract.image_to_string(img).strip()
    print(f"✅ EasyOCR recognized CAPTCHA text: '{easyocr_captcha_text}'")

    if easyocr_captcha_text.lower() != pytesseract_captcha_text.lower():
        print(f"⚠️  OCR mismatch: EasyOCR='{easyocr_captcha_text}' vs Tesseract='{pytesseract_captcha_text}'")
        return [easyocr_captcha_text, pytesseract_captcha_text]

    return [easyocr_captcha_text]


def take_captcha_screenshot(page):
    # Check if CAPTCHA canvas is visible

    # Look for CAPTCHA canvas element with id "captcha-img"
    captcha_canvas = page.locator("#captchaCanvas")
    if captcha_canvas.is_visible():
        print("✅ CAPTCHA canvas detected (id: captcha-img)!")

        # Get complete HTML content including the popup
        html_filename = save_page(page, "captcha_popup.html")

        print(f"✅ Complete HTML saved to: {html_filename}")
        print(f"📄 Open this file in your browser for manual analysis")

        # Take screenshot of the canvas area for easier viewing
        # captcha_screenshot = f"captcha_canvas_{timestamp}.png"
        captcha_screenshot = "captcha_canvas.png"
        captcha_canvas.screenshot(path=captcha_screenshot)
        print(f"📸 CAPTCHA canvas screenshot saved to: {captcha_screenshot}")
        return captcha_screenshot


def save_page(page, page_name):
    complete_html = page.content()

    # Save HTML to file with timestamp
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    html_filename = page_name + f"_{timestamp}.html"
    with open(html_filename, "w", encoding="utf-8") as f:
        f.write(complete_html)
    return html_filename


def submit_captcha(page, captcha_text, reload=False):

    if captcha_text and captcha_text.strip():
        print(f"🤖 Attempting to auto-fill CAPTCHA with: '{captcha_text.strip()}'")
        # Look for CAPTCHA input field
        captcha_input = page.locator("input[name='captcha'], input[id='customCaptchaInput'], input[placeholder*='captcha' i]")
        if captcha_input.is_visible():
            captcha_input.fill(captcha_text.strip())
            print("✅ CAPTCHA text filled automatically")
        else:
            print("❌ CAPTCHA input field not found. Please enter manually.")
            # input("Press Enter after solving the CAPTCHA: ")
    else:
        print("Empty captcha , exiting captcha submission")

    # Look for and click the submit button in the CAPTCHA popup
    submit_buttons = page.locator("button[type='submit'], button:has-text('Submit'), button:has-text('Search')")
    if submit_buttons.count() > 0:
        print(f"Found {submit_buttons.count()} submit button(s)")
        # Click the first visible submit button
        for i in range(submit_buttons.count()):
            if submit_buttons.nth(i).is_visible():
                print(f"Clicking submit button {i+1}")
                submit_buttons.nth(i).click()
                break

    sleep(3)


def has_captcha_error(page):
    sleep(2)
    error_text = page.locator("p:has-text('The captcha entered is incorrect'), p:has-text('Please retry')")
    print("refreshing the captcha if error found")
    if error_text.is_visible():
        print("⚠️  CAPTCHA error detected: 'The captcha entered is incorrect. Please retry.'")

        print("🔄 Clicking refresh button to retry CAPTCHA...")
        return True
    else:
        print("✅ No CAPTCHA error detected")
        return False


def refresh_captcha(page):

    # Click the refresh button with id 'refresh'
    refresh_button = page.locator("#refresh-img")
    if refresh_button.is_visible():
        refresh_button.click()
        print("✅ Refresh button clicked, sleeping for 5 seconds before retrying...")
        sleep(5)
        return True
    else:
        print("❌ Refresh button not found")
        return True


def generate_case_combinations(s: str, ambiguous_chars: Optional[Iterable[str]] = ["o", "O", "0", "l", "I", "1"]) -> list:
    from itertools import product

    if ambiguous_chars is not None:
        amb_set = set(ch.lower() for ch in ambiguous_chars)
    else:
        amb_set = None
    parts = []
    for ch in s:
        if ch.isalpha() and (amb_set is None or ch.lower() in amb_set):
            parts.append([ch.lower(), ch.upper()])
        else:
            parts.append([ch])
    print(parts)
    return ["".join(p) for p in product(*parts)]


def search_company(company_name, repeat_count=1):
    with sync_playwright() as p:
        # Launch browser
        # browser = p.chromium.launch(headless=False)
        browser = p.firefox.launch(headless=False)
        page = browser.new_page()

        submit_search(page, company_name)
        while repeat_count > 0:
            repeat_count -= 1
            captcha_screenshot = take_captcha_screenshot(page)
            captcha_text_recognized = extract_text_from_captcha(captcha_screenshot)
            if not captcha_text_recognized:
                print("❌ CAPTCHA text could not be recognized. Refreshing CAPTCHA...")
                refresh_captcha(page)
                continue
            for captcha in captcha_text_recognized:
                for captcha_combination in generate_case_combinations(captcha):
                    submit_captcha(page, captcha_combination)
                    if not has_captcha_error(page):
                        print("✅ ---------------- CAPTCHA solved successfully! with text:", captcha_combination)
                        save_page(page, f"search_result_{company_name}")

                        sleep(10)
                        browser.close()
                        return
            refresh_captcha(page)
            sleep(2)


if __name__ == "__main__":

    company_names = ["mphasis", "ust", "testcompany123"]
    for cn in company_names:
        print(f"\n\n=== Searching for company name: {cn} ===\n\n")
        search_company(cn, 10)
