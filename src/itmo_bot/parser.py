# src/itmo_bot/parser.py
import requests
from bs4 import BeautifulSoup
import json
import re
import logging
import os
from PyPDF2 import PdfReader
PDF_LIB = 'PyPDF2'


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def clean_text(text):
    if text:
        cleaned = re.sub(r'\s+', ' ', text.strip())
        return cleaned
    return ""

def extract_text_from_pdf(pdf_path):
    if not PDF_LIB or not os.path.exists(pdf_path):
        logger.warning(f"PDF файл {pdf_path} не найден или библиотека для парсинга PDF отсутствует.")
        return ""

    text = ""

    if PDF_LIB == 'PyPDF2':
        with open(pdf_path, 'rb') as file:
            reader = PdfReader(file)
            for page in reader.pages:
                text += page.extract_text() + "\n"

    
    return clean_text(text)

def parse_program_data(url, pdf_filename=None):
    logger.info(f"Начинаю парсинг данных с {url}")
    try:
        response = requests.get(url)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'html.parser')
    except requests.exceptions.RequestException as e:
        logger.error(f"Ошибка при запросе к {url}: {e}")
        return None

    program_info = {"url": url, "title": "Название не найдено"}

    try:
        title_elem = soup.find('h1')
        program_info["title"] = clean_text(title_elem.text) if title_elem else "Название не найдено"

        details = {}
        detail_labels = soup.find_all(['div', 'span', 'p'], string=re.compile(r'(форма|длительность|язык|стоимость|общежитие|военный|аккредитац|дополн).*', re.I))
        for label in detail_labels:
             key_text = clean_text(label.text).lower()
             value_elem = label.find_next_sibling() or label.find_next(['span', 'div', 'p', 'strong']) or label.next_sibling
             value_text = ""
             if value_elem:
                 if isinstance(value_elem, str):
                     value_text = clean_text(value_elem)
                 else:
                     value_text = clean_text(value_elem.text if hasattr(value_elem, 'text') else str(value_elem))

             if 'форма' in key_text and 'обучения' in key_text:
                 details['form'] = value_text
             elif 'длительность' in key_text:
                 details['duration'] = value_text
             elif 'язык' in key_text and 'обучения' in key_text:
                 details['language'] = value_text
             elif 'стоимость' in key_text:
                 cost_match = re.search(r'(\d[\d\s]*)\s*[₽руб]', value_text)
                 if cost_match:
                     try:
                         details['cost'] = int(cost_match.group(1).replace(' ', ''))
                     except ValueError:
                         details['cost'] = value_text
                 else:
                     details['cost'] = value_text
             elif 'общежитие' in key_text:
                 details['dormitory'] = value_text
             elif 'военный' in key_text and 'центр' in key_text:
                 details['military_center'] = value_text
             elif 'гос.' in key_text and 'аккредитац' in key_text:
                 details['accreditation'] = value_text
             elif 'дополнительные' in key_text and 'возможности' in key_text:
                 details['opportunities'] = value_text
        program_info["details"] = details

        manager_data = {}
        manager_section = soup.find(string=re.compile(r'Менеджер\s*программы', re.I))
        if manager_section:
            manager_block = manager_section.find_parent(['div', 'section']) or manager_section.parent
            name_elem = manager_block.find(string=re.compile(r'^[А-Я][а-я]+\s+[А-Я][а-я]+'))
            manager_data["name"] = clean_text(name_elem) if name_elem else "Не указано"
            contacts = {}
            contact_links = manager_block.find_all('a', href=True)
            for link in contact_links:
                href = link.get('href', '')
                link_text = clean_text(link.text)
                if href.startswith('mailto:'):
                    contacts['email'] = href[7:]
                    if link_text and '@' not in contacts.get('email', ''):
                         contacts['email'] = link_text
                elif href.startswith('tel:'):
                    contacts['phone'] = href[4:]
                elif not href.startswith('#') and ('@' in link_text or '+' in link_text or re.search(r'\d{3,}', link_text)):
                    if '@' in link_text:
                        contacts['email'] = link_text
                    elif re.search(r'[\d\+\-\(\)\s]+', link_text):
                         contacts['phone'] = link_text
            manager_data["contacts"] = contacts
        program_info["manager"] = manager_data

        dates_data = {"exam_dates": []}
        main_dates_section = soup.find('div', string=re.compile(r'Основные\s*даты', re.I)) or soup.find('h3', string=re.compile(r'Основные\s*даты', re.I))
        if main_dates_section:
             dates_block = main_dates_section.find_next('div') or main_dates_section.parent
             if dates_block:
                 date_pattern = r'\d{2}\.\d{2}\.\d{4}'
                 text_content = dates_block.get_text()
                 found_dates = re.findall(date_pattern, text_content)
                 dates_data["exam_dates"] = sorted(list(set(found_dates)))
        else:
             dates_section = soup.find(string=re.compile(r'Даты.*вступительного', re.I))
             if dates_section:
                 dates_block = dates_section.find_parent(['div', 'section']) or dates_section.parent
                 date_pattern = r'\d{2}\.\d{2}\.\d{4}'
                 text_content = dates_block.get_text()
                 found_dates = re.findall(date_pattern, text_content)
                 dates_data["exam_dates"] = sorted(list(set(found_dates)))
        program_info["dates"] = dates_data

        directions_data = []
        directions_section = soup.find('div', string=re.compile(r'направления\s*подготовки', re.I)) or soup.find('h2', string=re.compile(r'направления\s*подготовки', re.I))
        if directions_section:
            directions_block = directions_section.find_next('div') or directions_section.find_next('ul') or directions_section.parent
            if directions_block:
                direction_items = directions_block.find_all('li') or [directions_block]
                for item in direction_items:
                    item_text = clean_text(item.text) if item.name != 'div' else clean_text(item.get_text())
                    code_match = re.search(r'(\d{2}\.\d{2}\.\d{2})', item_text)
                    if code_match:
                        code = code_match.group(1)
                        lines = [l.strip() for l in item_text.split('\n') if l.strip()]
                        name = lines[1] if len(lines) > 1 else "Название не найдено"
                        places = {"budget": 0, "target": 0, "contract": 0}
                        for line in lines:
                            if 'бюджетных' in line:
                                budget_match = re.search(r'(\d+)', line)
                                if budget_match:
                                    places["budget"] = int(budget_match.group(1))
                            elif 'целевая' in line:
                                target_match = re.search(r'(\d+)', line)
                                if target_match:
                                    places["target"] = int(target_match.group(1))
                            elif 'контрактных' in line:
                                contract_match = re.search(r'(\d+)', line)
                                if contract_match:
                                    places["contract"] = int(contract_match.group(1))
                        directions_data.append({
                            "code": code,
                            "name": name,
                            "places": places
                        })
        program_info["directions"] = directions_data

        about_section = soup.find(string=re.compile(r'^\s*о\s*программе\s*$', re.I)) or soup.find('h2', string=re.compile(r'о\s*программе', re.I))
        if about_section:
            about_block = about_section.find_next('div') or about_section.find_next('p') or about_section.parent
            program_info["about"] = clean_text(about_block.text) if about_block else "Описание не найдено"
        else:
            potential_about_ps = soup.find_all('p')
            for p in potential_about_ps:
                p_text = clean_text(p.text)
                if len(p_text) > 100 and ('ai' in p_text.lower() or 'искусственн' in p_text.lower() or 'проект' in p_text.lower()):
                    program_info["about"] = p_text
                    break
            if "about" not in program_info:
                program_info["about"] = "Раздел 'О программе' не найден."

        partners_data = {"images_alt": []}
        partners_section = soup.find(string=re.compile(r'партнеры\s*программы', re.I)) or soup.find('h2', string=re.compile(r'партнеры', re.I))
        if partners_section:
            partners_block = partners_section.find_next('div') or partners_section.parent
            partner_images = partners_block.find_all('img', alt=True) if partners_block else []
            for img in partner_images:
                alt_text = clean_text(img.get('alt', ''))
                if alt_text and not re.search(r'(partner|image|иконка)', alt_text, re.I):
                    partners_data["images_alt"].append(alt_text)
        program_info["partners"] = partners_data

        team_data = []
        team_section = soup.find(string=re.compile(r'Команда\s*образовательной\s*программы', re.I)) or soup.find('h2', string=re.compile(r'Команда', re.I))
        if team_section:
            team_block = team_section.find_next('div') or team_section.parent
            if team_block:
                 potential_names = team_block.find_all(string=re.compile(r'^[А-Я][а-я]+\s+[А-Я][а-я]+'))
                 for name_text in potential_names:
                     parent = name_text.parent
                     if parent.name in ['strong', 'h3', 'p', 'div']:
                         name = clean_text(name_text)
                         position = ""
                         degree = ""
                         next_elem = parent.find_next_sibling()
                         if next_elem and next_elem.name in ['p', 'div', 'span']:
                             position = clean_text(next_elem.text)
                         elif isinstance(next_elem, str):
                             position = clean_text(next_elem)
                         parent_text = clean_text(parent.parent.text) if parent.parent else ""
                         degree_match = re.search(r'(кандидат|доктор)[^,]*наук', parent_text)
                         if degree_match:
                             degree = degree_match.group(0)
                         team_data.append({
                             "name": name,
                             "position": position,
                             "degree": degree
                         })
        program_info["team"] = team_data

        plan_data = {"text": "", "link": ""}
        plan_section = soup.find(string=re.compile(r'Учебный\s*план', re.I)) or soup.find('h2', string=re.compile(r'Учебный\s*план', re.I))
        if plan_section:
            plan_block = plan_section.find_next('div') or plan_section.parent
            if plan_block:
                plan_data["text"] = clean_text(plan_block.text)
                download_link = plan_block.find('a', href=re.compile(r'\.(pdf|docx?)'))
                if download_link:
                    plan_data["link"] = download_link.get('href', '')
                    if not plan_data["link"].startswith('http'):
                        from urllib.parse import urljoin
                        plan_data["link"] = urljoin(url, plan_data["link"])
        
        if pdf_filename and os.path.exists(f"data/{pdf_filename}"):
            plan_data["pdf_text"] = extract_text_from_pdf(f"data/{pdf_filename}")
        program_info["study_plan"] = plan_data

        career_data = {"text": ""}
        career_section = soup.find(string=re.compile(r'Карьера', re.I)) or soup.find('h2', string=re.compile(r'Карьера', re.I))
        if career_section:
            career_block = career_section.find_next('div') or career_section.parent
            career_data["text"] = clean_text(career_block.text) if career_block else ""
        program_info["career"] = career_data

        reviews_data = []
        reviews_section = soup.find(string=re.compile(r'отзывы\s*выпускников', re.I)) or soup.find('h2', string=re.compile(r'отзывы', re.I))
        if reviews_section:
            reviews_block = reviews_section.find_next('div') or reviews_section.parent
            if reviews_block:
                review_ps = reviews_block.find_all('p')
                for p in review_ps:
                    text = clean_text(p.text)
                    if len(text) > 50 and ('учился' in text or 'обучение' in text or 'программа' in text):
                        author = "Аноним"
                        next_sibling = p.find_next_sibling()
                        if next_sibling and isinstance(next_sibling, str):
                            potential_author = clean_text(next_sibling)
                            if re.match(r'^[А-Я][а-я]+\s+[А-Я][а-я]+$', potential_author):
                                author = potential_author
                        reviews_data.append({"text": text, "author": author, "year": ""})
        program_info["reviews"] = reviews_data

        admission_data = {"text": ""}
        admission_section = soup.find(string=re.compile(r'Как\s*поступить', re.I)) or soup.find('h2', string=re.compile(r'Как\s*поступить', re.I))
        if admission_section:
            admission_block = admission_section.find_next('div') or admission_section.parent
            admission_data["text"] = clean_text(admission_block.text) if admission_block else ""
        program_info["admission"] = admission_data

        scholarships_data = {"text": ""}
        scholarships_section = soup.find(string=re.compile(r'Стипендии', re.I)) or soup.find('h2', string=re.compile(r'Стипендии', re.I))
        if scholarships_section:
            scholarships_block = scholarships_section.find_next('div') or scholarships_section.parent
            scholarships_data["text"] = clean_text(scholarships_block.text) if scholarships_block else ""
        program_info["scholarships"] = scholarships_data

        international_data = {"text": ""}
        international_section = soup.find(string=re.compile(r'Международные\s*возможности', re.I)) or soup.find('h2', string=re.compile(r'международные\s*возможности', re.I))
        if international_section:
            international_block = international_section.find_next('div') or international_section.parent
            international_data["text"] = clean_text(international_block.text) if international_block else ""
        program_info["international"] = international_data

        faq_data = {"text": ""}
        faq_section = soup.find(string=re.compile(r'Часто\s*задаваемые\s*вопросы', re.I)) or soup.find('h2', string=re.compile(r'Часто\s*задаваемые\s*вопросы', re.I)) or soup.find('h2', string=re.compile(r'FAQ', re.I))
        if faq_section:
            faq_block = faq_section.find_next('div') or faq_section.parent
            faq_data["text"] = clean_text(faq_block.text) if faq_block else ""
        program_info["faq"] = faq_data

        main_content = soup.find('main') or soup.find('div', class_=re.compile(r'main|content', re.I)) or soup
        program_info["full_text"] = clean_text(main_content.text)

    except Exception as e:
        logger.error(f"Ошибка при парсинге данных с {url}: {e}", exc_info=True)
        if not program_info.get("title") or program_info["title"] == "Название не найдено":
             program_info["title"] = "Ошибка парсинга"
        program_info["parsing_error"] = str(e)

    logger.info(f"Парсинг данных с {url} завершен.")
    return program_info

def save_program_data(program_info, filename):
    if program_info:
        filepath = f"data/{filename}"
        logger.info(f"Сохраняю данные в {filepath}")
        with open(filepath, 'w', encoding='utf-8') as file:
            json.dump(program_info, file, ensure_ascii=False, indent=4)
        logger.info(f"Данные успешно сохранены в {filepath}")
    else:
        logger.warning(f"Нет данных для сохранения в {filename}")

def load_program_data(filename):
    try:
        filepath = f"data/{filename}"
        logger.info(f"Загружаю данные из {filepath}")
        with open(filepath, 'r', encoding='utf-8') as file:
            data = json.load(file)
        logger.info(f"Данные успешно загружены из {filepath}")
        return data
    except FileNotFoundError:
        logger.warning(f"Файл {filepath} не найден.")
        return None
    except json.JSONDecodeError as e:
        logger.error(f"Ошибка декодирования JSON из {filepath}: {e}")
        return None

def fetch_and_save_program_data():
    programs = {
        "ai_program": ("https://abit.itmo.ru/program/master/ai", "10033-abit.pdf"),
        "ai_product_program": ("https://abit.itmo.ru/program/master/ai_product", "10130-abit.pdf")
    }
    
    for key, (url, pdf_filename) in programs.items():
        program_info = parse_program_data(url, pdf_filename)
        save_program_data(program_info, f"{key}.json")

if __name__ == "__main__":
    fetch_and_save_program_data()