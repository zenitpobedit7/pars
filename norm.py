import pandas as pd
import webbrowser
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import re
import time
import threading
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.common.exceptions import TimeoutException, WebDriverException
from webdriver_manager.chrome import ChromeDriverManager
class OzonPriceParser:
    def __init__(self):
        self.ozon_data = {}
        self.driver = None
        self.is_running = False
        self.parsing_stats = {
            'total_products_found': 0,
            'products_with_price': 0,
            'products_without_price': 0,
            'cards_processed': 0,
            'cards_failed': 0,
            'pages_processed': 0
        }
        
    def log(self, message, level="INFO"):
        """Детальное логирование работы парсера"""
        timestamp = time.strftime("%H:%M:%S")
        log_message = f"[{timestamp}] [{level}] {message}"
        print(log_message)
        
    def init_driver(self):
        """Инициализация браузера с автоматической установкой драйвера"""
        try:
            self.log("Инициализация Chrome драйвера...")
            chrome_options = Options()
            
            # Базовые настройки
            chrome_options.add_argument('--disable-blink-features=AutomationControlled')
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
            chrome_options.add_experimental_option('useAutomationExtension', False)
            
            # Убираем проблемные настройки GPU
            chrome_options.add_argument('--disable-gpu')
            chrome_options.add_argument('--no-sandbox')
            chrome_options.add_argument('--disable-dev-shm-usage')
            
            # Пользовательские настройки
            chrome_options.add_argument('--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
            chrome_options.add_argument('--window-size=1920,1080')
            
            # Устанавливаем масштаб 50%
            chrome_options.add_argument('--force-device-scale-factor=0.5')
            
            # Включаем изображения для корректной работы сайта
            prefs = {
                'profile.default_content_setting_values': {
                    'images': 1,
                    'plugins': 1,
                    'popups': 2,
                }
            }
            chrome_options.add_experimental_option('prefs', prefs)
            
            # Автоматическая загрузка и настройка ChromeDriver
            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=chrome_options)
            
            # Устанавливаем таймауты
            self.driver.set_page_load_timeout(60)
            self.driver.set_script_timeout(60)
            
            # Скрываем автоматизацию
            self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            
            self.log("Chrome драйвер успешно инициализирован")
            return True
        except Exception as e:
            self.log(f"Ошибка инициализации браузера: {e}", "ERROR")
            return False
    
    def parse_shop_prices(self, shop_url, progress_callback=None):
        """Парсит цены со всех страниц магазина Ozon с улучшенным парсингом"""
        if not self.driver:
            if not self.init_driver():
                raise Exception("Не удалось инициализировать браузер")
        
        self.is_running = True
        all_products = {}
        page = 1
        max_pages = 15  # Увеличили лимит страниц
        
        # Сброс статистики
        self.parsing_stats = {
            'total_products_found': 0,
            'products_with_price': 0,
            'products_without_price': 0,
            'cards_processed': 0,
            'cards_failed': 0,
            'pages_processed': 0
        }
        
        try:
            while self.is_running and page <= max_pages:
                # Формируем URL с пагинацией
                if page == 1:
                    url = shop_url
                else:
                    # Правильное формирование URL для пагинации
                    base_url = shop_url.split('?')[0]
                    if '?' in shop_url:
                        params = shop_url.split('?')[1]
                        # Удаляем старый параметр page если есть
                        params = re.sub(r'&?page=\d+', '', params)
                        url = f"{base_url}?{params}&page={page}"
                    else:
                        url = f"{shop_url}?page={page}"
                
                self.log(f"Парсинг страницы {page}: {url}")
                
                if progress_callback:
                    progress_callback(f"Загрузка страницы {page}...")
                
                # Открываем страницу
                try:
                    self.driver.set_page_load_timeout(60)
                    self.driver.get(url)
                    self.log(f"Успешно загружена страница {page}")
                except TimeoutException:
                    self.log(f"Таймаут загрузки страницы {page}, пробуем продолжить...", "WARNING")
                    page += 1
                    continue
                
                # Устанавливаем масштаб 50% для загрузки всех товаров
                self.driver.execute_script("document.body.style.zoom='0.5'")
                self.log("Установлен масштаб страницы 50%")
                
                # Ожидаем полной загрузки страницы
                if not self._wait_for_page_load():
                    self.log(f"Не удалось загрузить страницу {page}, пробуем следующую...", "WARNING")
                    page += 1
                    continue
                
                # Агрессивная прокрутка для загрузки всех товаров
                self._scroll_page_aggressive()
                
                # Сохраняем HTML для отладки (первая страница)
                if page == 1:
                    self._save_debug_html()
                
                # УЛУЧШЕННЫЙ парсинг всех возможных товаров с фильтрацией рекомендованных
                products = self._parse_products_enhanced()
                
                if products:
                    # Добавляем новые товары
                    new_products_count = 0
                    for sku, product_data in products.items():
                        if sku not in all_products:
                            all_products[sku] = product_data
                            new_products_count += 1
                    
                    self.parsing_stats['pages_processed'] += 1
                    self.log(f"Страница {page}: найдено {len(products)} товаров (новых: {new_products_count})")
                    self.log(f"Всего товаров: {len(all_products)}")
                    
                    if progress_callback:
                        progress_callback(f"Обработано страниц: {page}, товаров: {len(all_products)}")
                else:
                    self.log(f"На странице {page} не удалось найти товары", "WARNING")
                    # Если на первой странице нет товаров, прерываем
                    if page == 1:
                        break
                
                # Улучшенная проверка пагинации
                if not self._has_next_page_improved(page):
                    self.log("Следующая страница не найдена - завершение парсинга")
                    break
                    
                page += 1
                time.sleep(2)
                
                # Если собрали достаточно товаров, можно остановиться
                if len(all_products) >= 200:
                    self.log(f"Собрано достаточно товаров ({len(all_products)}), завершаем парсинг")
                    break
                
        except Exception as e:
            self.log(f"Критическая ошибка при парсинге: {e}", "ERROR")
            import traceback
            traceback.print_exc()
        
        self.ozon_data = all_products
        
        # Вывод итоговой статистики
        self.log("=" * 50)
        self.log("ИТОГОВАЯ СТАТИСТИКА ПАРСИНГА:")
        self.log(f"Обработано страниц: {self.parsing_stats['pages_processed']}")
        self.log(f"Всего найдено товаров: {len(all_products)}")
        self.log(f"Товаров с ценой: {self.parsing_stats['products_with_price']}")
        self.log(f"Товаров без цены: {self.parsing_stats['products_without_price']}")
        self.log(f"Обработано карточек: {self.parsing_stats['cards_processed']}")
        self.log(f"Ошибок обработки карточек: {self.parsing_stats['cards_failed']}")
        self.log("=" * 50)
        
        self.is_running = False
        self.log(f"Парсинг завершен. Всего найдено товаров: {len(all_products)}")
        return all_products
    
    def _wait_for_page_load(self):
        """Ожидает полной загрузки страницы"""
        try:
            self.log("Ожидание загрузки страницы...")
            
            # Ждем загрузки основного контента
            WebDriverWait(self.driver, 30).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            
            # Ждем появления товаров - расширенный список селекторов
            WebDriverWait(self.driver, 25).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, ".tile-root, [class*='tile'], [data-widget*='searchResults'], .s3i_24, .widget-search-result, .o6i"))
            )
            
            # Дополнительное ожидание для динамического контента
            time.sleep(3)
            self.log("Страница успешно загружена")
            return True
            
        except Exception as e:
            self.log(f"Ошибка при ожидании загрузки страницы: {e}", "ERROR")
            return False
    
    def _scroll_page_aggressive(self):
        """Агрессивная прокрутка страницы для загрузки всех товаров"""
        try:
            self.log("Начало агрессивной прокрутки страницы...")
            
            # Прокрутка до конца несколько раз для полной загрузки
            last_height = self.driver.execute_script("return document.body.scrollHeight")
            scroll_attempts = 0
            max_scroll_attempts = 10  # Увеличили количество попыток прокрутки
            
            while scroll_attempts < max_scroll_attempts:
                # Прокручиваем до конца
                self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(2)
                
                # Проверяем новую высоту
                new_height = self.driver.execute_script("return document.body.scrollHeight")
                if new_height == last_height:
                    break
                
                last_height = new_height
                scroll_attempts += 1
                self.log(f"Прокрутка {scroll_attempts}/{max_scroll_attempts}, высота: {new_height}")
            
            # Дополнительная прокрутка для активации ленивой загрузки
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight / 4);")
            time.sleep(1)
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight / 2);")
            time.sleep(1)
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight * 3/4);")
            time.sleep(1)
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(2)
            
            self.log("Агрессивная прокрутка завершена")
            
        except Exception as e:
            self.log(f"Ошибка при прокрутке: {e}", "ERROR")
    
    def _parse_products_enhanced(self):
        """Улучшенный парсинг товаров с лучшим извлечением цен и фильтрацией рекомендованных"""
        products = {}
        
        try:
            self.log("Запуск улучшенного парсинга товаров...")
            
            # Основной метод: JavaScript парсинг с улучшенным поиском цен
            js_products = self._parse_products_js_enhanced()
            products.update(js_products)
            self.log(f"JavaScript метод: найдено {len(js_products)} товаров")
            
            # Дополнительный метод: парсинг через карточки с улучшенным поиском цен
            card_products = self._parse_products_from_cards_enhanced()
            
            # Объединяем результаты, отдавая приоритет JavaScript методу
            for sku, product_data in card_products.items():
                if sku not in products:
                    products[sku] = product_data
            
            self.log(f"После объединения методов: всего {len(products)} товаров")
            
        except Exception as e:
            self.log(f"Ошибка при улучшенном парсинге: {e}", "ERROR")
            import traceback
            traceback.print_exc()
            
        return products
    
    def _parse_products_js_enhanced(self):
        """Улучшенный JavaScript-парсинг с лучшим поиском цен и фильтрацией рекомендованных"""
        products = {}
        
        try:
            self.log("Запуск JavaScript парсинга...")
            
            js_code = """
            // Устанавливаем масштаб для лучшего отображения
            document.body.style.zoom = '0.5';
            
            function extractPrice(text) {
                if (!text) return null;
                
                // Убираем все пробелы и нецифровые символы, кроме ₽
                let cleanText = text.replace(/[\\s ]/g, '');
                
                // Ищем формат "1234₽", "1,234₽", "1234 руб" и т.д.
                let priceMatch = cleanText.match(/(\\d+[.,]?\\d*)\\s*[₽руб]/);
                if (priceMatch) {
                    let priceStr = priceMatch[1].replace(',', '').replace('.', '');
                    let price = parseInt(priceStr);
                    if (price >= 10) { // Минимальная цена 10 рублей
                        return price;
                    }
                }
                
                // Если не нашли с символом валюты, ищем просто числа
                let numbers = cleanText.match(/\\d+/g);
                if (numbers) {
                    // Ищем самое большое число (скорее всего это цена)
                    let maxNumber = 0;
                    for (let num of numbers) {
                        let n = parseInt(num);
                        if (n > maxNumber && n < 1000000) { // Разумный лимит цены
                            maxNumber = n;
                        }
                    }
                    if (maxNumber >= 10) {
                        return maxNumber;
                    }
                }
                
                return null;
            }
            
            var products = {};
            var processedSKUs = new Set();
            
            // Ищем ВСЕ возможные карточки товаров
            var productSelectors = [
                '.tile-root',
                '.s3i_24',
                '[class*="tile"]',
                '[data-widget*="searchResults"]',
                '.widget-search-result',
                '.o6i',
                '.oi6'
            ];
            
            var allCards = [];
            for (var selector of productSelectors) {
                var cards = document.querySelectorAll(selector);
                for (var card of cards) {
                    if (card.offsetParent !== null) { // Только видимые элементы
                        allCards.push(card);
                    }
                }
            }
            
            console.log('Всего найдено видимых карточек: ' + allCards.length);
            
            for (var i = 0; i < allCards.length; i++) {
                var card = allCards[i];
                
                // ФИЛЬТРАЦИЯ: Пропускаем рекомендованные товары
                var isRecommended = false;
                
                // Проверяем атрибут favlistslink
                if (card.hasAttribute('favlistslink')) {
                    isRecommended = true;
                }
                
                // Проверяем дочерние элементы на наличие атрибута favlistslink
                var favlistElements = card.querySelectorAll('[favlistslink]');
                if (favlistElements.length > 0) {
                    isRecommended = true;
                }
                
                // Проверяем классы рекомендованных товаров
                var cardHtml = card.outerHTML;
                if (cardHtml.includes('favlistslink') || 
                    cardHtml.includes('ozon://modal/favoritesListsSelect') ||
                    card.className.includes('recommended') ||
                    card.className.includes('featured')) {
                    isRecommended = true;
                }
                
                if (isRecommended) {
                    console.log('Пропущен рекомендованный товар');
                    continue;
                }
                
                // Ищем все ссылки на товары в карточке
                var links = card.querySelectorAll('a[href*="/product/"]');
                
                for (var j = 0; j < links.length; j++) {
                    var href = links[j].href;
                    var match = href.match(/\\/product\\/[^\\/]+-(\\d+)/);
                    
                    if (match && match[1].length >= 6) {
                        var sku = match[1];
                        
                        // Пропускаем уже обработанные SKU
                        if (processedSKUs.has(sku)) continue;
                        processedSKUs.add(sku);
                        
                        // Ищем цену в карточке - ВСЕ ВОЗМОЖНЫЕ МЕСТА
                        var price = null;
                        var name = 'Товар ' + sku;
                        
                        // Извлекаем название из URL
                        var nameMatch = href.match(/\\/product\\/([^\\/]+)-/);
                        if (nameMatch) {
                            name = nameMatch[1].replace(/-/g, ' ').substring(0, 100);
                        }
                        
                        // УЛУЧШЕННЫЙ поиск цены - проверяем все возможные элементы
                        var priceSelectors = [
                            '.c35_3_11-a1',        // Основной селектор цены
                            '.tsHeadline500Medium', // Заголовок с ценой
                            '.ui-av6',              // Другой селектор цены
                            '.x2d',                 // Еще один селектор
                            '[class*="price"]',     // Любой элемент с price в классе
                            '[class*="Price"]',     // Любой элемент с Price в классе
                            '.tile-price',          // Селектор цены в плитке
                            '.yo2',                 // Красные ценники
                            '.x2h .yo2',           // Красные ценники в определенных блоках
                            '.c308-a0',            // Новый селектор цены
                            '.c3082-a0'            // Другой вариант селектора цены
                        ];
                        
                        // Сначала ищем в специализированных элементах цены
                        for (var k = 0; k < priceSelectors.length; k++) {
                            var priceElements = card.querySelectorAll(priceSelectors[k]);
                            for (var l = 0; l < priceElements.length; l++) {
                                var priceText = priceElements[l].textContent || priceElements[l].innerText;
                                var foundPrice = extractPrice(priceText);
                                if (foundPrice) {
                                    price = foundPrice;
                                    break;
                                }
                            }
                            if (price) break;
                        }
                        
                        // Если цена не найдена, ищем в тексте всей карточки
                        if (!price) {
                            var cardText = card.textContent || card.innerText;
                            price = extractPrice(cardText);
                        }
                        
                        // УЛУЧШЕННЫЙ поиск названия
                        var nameSelectors = [
                            '.tsBody500Medium',     // Основной селектор названия
                            '.tsBodyL500Medium',
                            '.tsBodyM500Medium', 
                            '.tsBodyS500Medium',
                            '[class*="title"]',
                            '[class*="name"]',
                            '.x2h',
                            '.bq03_0_4-a .tsBody500Medium',  // Специфичный селектор из HTML
                            '.c34-a1'                        // Новый селектор названия
                        ];
                        
                        // Ищем название в карточке
                        for (var m = 0; m < nameSelectors.length; m++) {
                            var nameElements = card.querySelectorAll(nameSelectors[m]);
                            for (var n = 0; n < nameElements.length; n++) {
                                var nameText = (nameElements[n].textContent || nameElements[n].innerText).trim();
                                if (nameText && nameText.length > 10 && !nameText.includes('₽') && !nameText.match(/\\d/)) {
                                    name = nameText.substring(0, 100);
                                    break;
                                }
                            }
                            if (name !== 'Товар ' + sku) break;
                        }
                        
                        products[sku] = {name: name, price: price};
                    }
                }
            }
            
            console.log('Уникальных товаров найдено: ' + Object.keys(products).length);
            return products;
            """
            
            products = self.driver.execute_script(js_code)
            self.log(f"JavaScript парсинг завершен: {len(products)} товаров")
            
        except Exception as e:
            self.log(f"Ошибка при улучшенном JavaScript-парсинге: {e}", "ERROR")
            
        return products or {}
    
    def _parse_products_from_cards_enhanced(self):
        """Улучшенный парсинг товаров через карточки с фильтрацией рекомендованных"""
        products = {}
        
        try:
            self.log("Запуск парсинга через карточки...")
            
            # Ищем все возможные карточки товаров
            selectors = [
                ".tile-root",
                ".s3i_24",
                '[class*="tile"]',
                '[data-widget*="searchResults"]',
                '.widget-search-result',
                '.o6i',
                '.oi6'
            ]
            
            all_cards = []
            for selector in selectors:
                try:
                    cards = self.driver.find_elements(By.CSS_SELECTOR, selector)
                    # Фильтруем только видимые элементы
                    visible_cards = [card for card in cards if card.is_displayed()]
                    all_cards.extend(visible_cards)
                    self.log(f"Селектор '{selector}': найдено {len(cards)} элементов ({len(visible_cards)} видимых)")
                except Exception as e:
                    self.log(f"Ошибка при поиске селектора '{selector}': {e}", "WARNING")
                    continue
            
            self.log(f"Всего найдено видимых карточек: {len(all_cards)}")
            
            # Убираем дубликаты карточек
            unique_cards = []
            seen_elements = set()
            
            for card in all_cards:
                try:
                    card_id = card.id
                    if card_id not in seen_elements:
                        seen_elements.add(card_id)
                        unique_cards.append(card)
                except:
                    unique_cards.append(card)
            
            self.log(f"После удаления дубликатов: {len(unique_cards)} карточек")
            
            # Парсим каждую карточку с улучшенным извлечением данных и фильтрацией
            for i, card in enumerate(unique_cards):
                if not self.is_running:
                    break
                
                try:
                    # ФИЛЬТРАЦИЯ: Пропускаем рекомендованные товары
                    if self._is_recommended_product(card):
                        self.log(f"Пропущен рекомендованный товар {i}", "DEBUG")
                        continue
                    
                    # Извлекаем данные с улучшенным поиском цен
                    product_data = self._extract_product_data_enhanced(card)
                    if product_data and product_data['sku']:
                        products[product_data['sku']] = {
                            'name': product_data['name'],
                            'price': product_data['price']
                        }
                        self.parsing_stats['cards_processed'] += 1
                    else:
                        self.parsing_stats['cards_failed'] += 1
                        
                except Exception as e:
                    self.parsing_stats['cards_failed'] += 1
                    self.log(f"Ошибка при обработке карточки {i}: {e}", "DEBUG")
                    continue
            
            self.log(f"Парсинг карточек завершен: обработано {self.parsing_stats['cards_processed']}, ошибок: {self.parsing_stats['cards_failed']}")
            
        except Exception as e:
            self.log(f"Ошибка при парсинге карточек: {e}", "ERROR")
            
        return products
    
    def _is_recommended_product(self, card):
        """Проверяет, является ли товар рекомендованным"""
        try:
            # Проверяем атрибут favlistslink у самой карточки
            if card.get_attribute('favlistslink'):
                return True
            
            # Проверяем дочерние элементы на наличие атрибута favlistslink
            favlist_elements = card.find_elements(By.CSS_SELECTOR, "[favlistslink]")
            if favlist_elements:
                return True
            
            # Проверяем HTML карточки на признаки рекомендованного товара
            card_html = card.get_attribute('outerHTML')
            if ('favlistslink' in card_html or 
                'ozon://modal/favoritesListsSelect' in card_html or
                'recommended' in card_html.lower() or
                'featured' in card_html.lower()):
                return True
            
            return False
            
        except Exception as e:
            self.log(f"Ошибка при проверке рекомендованного товара: {e}", "DEBUG")
            return False
    
    def _extract_product_data_enhanced(self, card):
        """Улучшенное извлечение данных из карточки с лучшим поиском цен"""
        try:
            # 1. Извлекаем SKU из ссылок в карточке
            sku = None
            links = card.find_elements(By.CSS_SELECTOR, "a[href*='/product/']")
            
            for link in links:
                try:
                    href = link.get_attribute('href')
                    if href:
                        sku_match = re.search(r'/product/[^/]+-(\d+)', href)
                        if sku_match:
                            sku_candidate = sku_match.group(1)
                            if len(sku_candidate) >= 6:
                                sku = sku_candidate
                                self.log(f"Найден SKU: {sku} в ссылке", "DEBUG")
                                break
                except Exception as e:
                    self.log(f"Ошибка при извлечении SKU из ссылки: {e}", "DEBUG")
                    continue
            
            if not sku:
                self.log("SKU не найден в карточке", "DEBUG")
                return None
            
            # 2. УЛУЧШЕННОЕ извлечение цены
            price = None
            
            # Расширенный список селекторов для цен на основе предоставленного HTML
            price_selectors = [
                ".c35_3_11-a1",        # Основной селектор цены из HTML
                ".tsHeadline500Medium", # Заголовок с ценой из HTML
                ".ui-av6",              # Другой селектор цены
                ".x2d",                 # Еще один селектор
                '[class*="price"]',     # Любой элемент с price в классе
                '[class*="Price"]',     # Любой элемент с Price в классе
                '.tile-price',          # Селектор цены в плитке
                '.yo2',                 # Красные ценники
                '.x2h .yo2',           # Красные ценники в определенных блоках
                '.c308-a0',            # Новый селектор цены
                '.c3082-a0'            # Другой вариант селектора цены
            ]
            
            price_found = False
            for selector in price_selectors:
                try:
                    price_elements = card.find_elements(By.CSS_SELECTOR, selector)
                    for price_element in price_elements:
                        if price_element.is_displayed():
                            price_text = price_element.text.strip()
                            if price_text:
                                self.log(f"Найден текст цены: '{price_text}' с селектором '{selector}'", "DEBUG")
                                
                                # Улучшенная очистка цены
                                clean_text = price_text.replace(' ', '').replace(' ', '')  # Убираем разные пробелы
                                
                                # Ищем формат "1234₽", "1,234₽", "1234 руб" и т.д.
                                price_match = re.search(r'(\d+[,.]?\d*)\s*[₽руб]', clean_text)
                                if price_match:
                                    price_str = price_match.group(1).replace(',', '').replace('.', '')
                                    if price_str.isdigit():
                                        price_candidate = int(price_str)
                                        if price_candidate >= 10:  # Минимальная цена 10 рублей
                                            price = price_candidate
                                            self.log(f"Цена успешно извлечена: {price} руб.", "DEBUG")
                                            price_found = True
                                            break
                                
                                # Если не нашли с символом валюты, ищем просто числа
                                if not price_found:
                                    numbers = re.findall(r'\d+', clean_text)
                                    if numbers:
                                        # Ищем самое большое число (скорее всего это цена)
                                        max_number = 0
                                        for num in numbers:
                                            n = int(num)
                                            if n > max_number and n < 1000000:  # Разумный лимит цены
                                                max_number = n
                                        if max_number >= 10:
                                            price = max_number
                                            self.log(f"Цена извлечена из чисел: {price} руб.", "DEBUG")
                                            price_found = True
                                            break
                    if price_found:
                        break
                except Exception as e:
                    self.log(f"Ошибка при поиске цены с селектором '{selector}': {e}", "DEBUG")
                    continue
            
            # 3. Если не нашли цену, ищем в тексте всей карточки
            if not price_found:
                try:
                    card_text = card.text
                    # Улучшенный поиск цены в тексте карточки
                    clean_text = card_text.replace(' ', '').replace(' ', '')
                    price_match = re.search(r'(\d+[,.]?\d*)\s*[₽руб]', clean_text)
                    if price_match:
                        price_str = price_match.group(1).replace(',', '').replace('.', '')
                        if price_str.isdigit() and int(price_str) >= 10:
                            price = int(price_str)
                            self.log(f"Цена найдена в тексте карточки: {price} руб.", "DEBUG")
                    else:
                        # Ищем просто числа
                        numbers = re.findall(r'\d+', clean_text)
                        if numbers:
                            max_number = 0
                            for num in numbers:
                                n = int(num)
                                if n > max_number and n < 1000000:
                                    max_number = n
                            if max_number >= 10:
                                price = max_number
                                self.log(f"Цена найдена из чисел в тексте: {price} руб.", "DEBUG")
                except Exception as e:
                    self.log(f"Ошибка при поиске цены в тексте карточки: {e}", "DEBUG")
                    pass
            
            # Обновляем статистику
            if price:
                self.parsing_stats['products_with_price'] += 1
            else:
                self.parsing_stats['products_without_price'] += 1
                self.log(f"Цена не найдена для SKU {sku}", "DEBUG")
            
            # 4. Извлекаем название
            name = f"Товар {sku}"
            try:
                # Пытаемся найти название в ссылке
                if links:
                    href = links[0].get_attribute('href')
                    if href:
                        name_match = re.search(r'/product/([^/]+)-\d+', href)
                        if name_match:
                            name_part = name_match.group(1)
                            name = name_part.replace('-', ' ')[:100]
                            self.log(f"Название извлечено из URL: {name}", "DEBUG")
                
                # Если не нашли в ссылке, ищем в карточке
                if name == f"Товар {sku}":
                    name_selectors = [
                        ".tsBody500Medium",     # Основной селектор названия из HTML
                        ".tsBodyL500Medium",
                        ".tsBodyM500Medium", 
                        ".tsBodyS500Medium",
                        '[class*="title"]',
                        '[class*="name"]',
                        '.x2h',
                        '.bq03_0_4-a .tsBody500Medium',  # Специфичный селектор из HTML
                        '.c34-a1'                        # Новый селектор названия
                    ]
                    
                    for name_selector in name_selectors:
                        try:
                            name_elements = card.find_elements(By.CSS_SELECTOR, name_selector)
                            for name_element in name_elements:
                                name_text = name_element.text.strip()
                                if (name_text and len(name_text) > 10 and 
                                    not any(char in name_text for char in ['₽', 'руб']) and
                                    not re.search(r'\d', name_text)):  # Исключаем текст с цифрами
                                    name = name_text[:100]
                                    self.log(f"Название найдено с селектором '{name_selector}': {name}", "DEBUG")
                                    break
                            if name != f"Товар {sku}":
                                break
                        except Exception as e:
                            self.log(f"Ошибка при поиске названия с селектором '{name_selector}': {e}", "DEBUG")
                            continue
            except Exception as e:
                self.log(f"Ошибка при извлечении названия: {e}", "DEBUG")
                pass
            
            self.parsing_stats['total_products_found'] += 1
            
            return {
                'name': name,
                'sku': sku,
                'price': price
            }
            
        except Exception as e:
            self.log(f"Ошибка улучшенного извлечения данных: {e}", "ERROR")
            return None
    
    def _has_next_page_improved(self, current_page):
        """Улучшенная проверка наличия следующей страницы"""
        try:
            self.log(f"Проверка наличия страницы {current_page + 1}...")
            
            # 1. Проверяем стандартные элементы пагинации
            next_selectors = [
                "//a[contains(., 'Дальше')]",
                "//a[contains(., 'Вперёд')]",
                "//button[contains(., 'Дальше')]",
                "//button[contains(., 'Вперёд')]",
                "//a[contains(@aria-label, 'Следующая')]",
                "//a[contains(@aria-label, 'Next')]",
                "//div[contains(@class, 'paginator')]//a[last()]",
                "//div[@data-widget='paginator']//a[last()]",
                "//a[contains(@class, 'pagination-next')]",
                "//a[contains(@class, 'next')]",
                "//a[contains(@class, 'pagination')]",
                "//button[contains(@class, 'pagination')]"
            ]
            
            for selector in next_selectors:
                try:
                    elements = self.driver.find_elements(By.XPATH, selector)
                    for element in elements:
                        if element.is_displayed() and element.is_enabled():
                            self.log(f"Найдена следующая страница через стандартный селектор: {selector}")
                            return True
                except Exception as e:
                    self.log(f"Ошибка при проверке селектора {selector}: {e}", "DEBUG")
                    continue
            
            # 2. Проверяем наличие ссылки на следующую страницу через номер
            try:
                next_page_links = self.driver.find_elements(By.CSS_SELECTOR, f"a[href*='page={current_page + 1}']")
                if next_page_links:
                    for link in next_page_links:
                        if link.is_displayed():
                            self.log(f"Найдена ссылка на страницу {current_page + 1}")
                            return True
            except Exception as e:
                self.log(f"Ошибка при поиске ссылки на страницу {current_page + 1}: {e}", "DEBUG")
                pass
            
            # 3. Проверяем через JavaScript
            js_check = """
            // Ищем все возможные элементы пагинации
            var paginationSelectors = [
                'a', 'button', 'div[class*="pagin"]', 
                'div[data-widget*="pagin"]', 'nav', 
                '[class*="pagination"]', '[data-widget*="pagination"]'
            ];
            
            for (var selector of paginationSelectors) {
                var elements = document.querySelectorAll(selector);
                for (var i = 0; i < elements.length; i++) {
                    var element = elements[i];
                    var text = (element.textContent || element.innerText || '').toLowerCase();
                    var href = element.href || '';
                    
                    if (text.includes('дальше') || text.includes('вперёд') || text.includes('next') || 
                        text.includes('>') || href.includes('page=')) {
                        
                        if (element.offsetParent !== null && !element.disabled) {
                            return true;
                        }
                    }
                }
            }
            return false;
            """
            
            has_next = self.driver.execute_script(js_check)
            if has_next:
                self.log("JavaScript подтвердил наличие следующей страницы")
                return True
            
            # 4. Проверяем, есть ли еще товары на странице
            try:
                product_count = len(self.driver.find_elements(By.CSS_SELECTOR, ".tile-root, .s3i_24, .widget-search-result"))
                self.log(f"На странице найдено {product_count} товаров")
                
                # Если товаров много, но следующая страница не найдена, возможно это последняя страница
                if product_count > 0:
                    self.log(f"На странице есть {product_count} товаров, но следующая страница не найдена")
                else:
                    self.log("На странице нет товаров")
            except Exception as e:
                self.log(f"Ошибка при подсчете товаров: {e}", "DEBUG")
                pass
            
            return False
            
        except Exception as e:
            self.log(f"Ошибка при проверке следующей страницы: {e}", "ERROR")
            return False
    
    def _save_debug_html(self):
        """Сохраняет HTML страницы для отладки"""
        try:
            html_content = self.driver.page_source
            with open("debug_page.html", "w", encoding="utf-8") as f:
                f.write(html_content)
            self.log("HTML страницы сохранен в debug_page.html")
        except Exception as e:
            self.log(f"Ошибка сохранения HTML: {e}", "ERROR")
    
    def close_driver(self):
        """Закрывает браузер"""
        self.is_running = False
        if self.driver:
            try:
                self.driver.quit()
                self.log("Браузер закрыт")
            except:
                pass
            finally:
                self.driver = None
class PriceComparatorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Ozon Price Comparator")
        self.root.geometry("1400x800")
        
        self.parser = OzonPriceParser()
        self.recommended_prices = {}
        self.is_parsing = False
        
        self.setup_ui()
    
    def setup_ui(self):
        # Главный фрейм
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Фрейм для управления
        control_frame = ttk.LabelFrame(main_frame, text="Управление")
        control_frame.pack(fill=tk.X, pady=(0, 10))
        
        # Поле для URL магазина
        url_frame = ttk.Frame(control_frame)
        url_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(url_frame, text="URL магазина Ozon:").pack(side=tk.LEFT)
        self.url_entry = ttk.Entry(url_frame, width=100)
        self.url_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        self.url_entry.insert(0, "https://www.ozon.ru/seller/avtozvuk-spb-222453/?miniapp=seller_222453")
        
        # Прогресс бар
        progress_frame = ttk.Frame(control_frame)
        progress_frame.pack(fill=tk.X, padx=5, pady=5)
        
        self.progress_var = tk.StringVar(value="Готов к работе")
        self.progress_label = ttk.Label(progress_frame, textvariable=self.progress_var)
        self.progress_label.pack(side=tk.LEFT)
        
        # Кнопки управления
        button_frame = ttk.Frame(control_frame)
        button_frame.pack(fill=tk.X, padx=5, pady=10)
        
        self.parse_button = ttk.Button(button_frame, text="🔄 Парсить цены", command=self.start_parsing)
        self.parse_button.pack(side=tk.LEFT, padx=5)
        
        ttk.Button(button_frame, text="📊 Загрузить Excel", command=self.load_excel).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="⚖️ Сравнить цены", command=self.compare_prices).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="🛑 Остановить парсинг", command=self.stop_parsing).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="🧹 Очистить таблицу", command=self.clear_table).pack(side=tk.LEFT, padx=5)
        
        # Статистика
        stats_frame = ttk.Frame(control_frame)
        stats_frame.pack(fill=tk.X, padx=5, pady=5)
        
        self.stats_var = tk.StringVar(value="Товаров: 0 | Страниц: 0")
        self.stats_label = ttk.Label(stats_frame, textvariable=self.stats_var)
        self.stats_label.pack(side=tk.LEFT)
        
        # Таблица для отображения данных
        table_frame = ttk.LabelFrame(main_frame, text="Результаты сравнения цен")
        table_frame.pack(fill=tk.BOTH, expand=True)
        
        columns = ("Название", "SKU", "Цена Ozon", "Рекомендованная цена", "Статус", "Разница", "Процент")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings", height=25)
        
        # Настройка колонок
        column_config = {
            "Название": 250,
            "SKU": 120,
            "Цена Ozon": 120,
            "Рекомендованная цена": 150,
            "Статус": 100,
            "Разница": 120,
            "Процент": 100
        }
        
        for col in columns:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=column_config[col])
        
        # Scrollbar для таблицы
        v_scrollbar = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        h_scrollbar = ttk.Scrollbar(table_frame, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscrollcommand=v_scrollbar.set, xscrollcommand=h_scrollbar.set)
        
        self.tree.grid(row=0, column=0, sticky='nsew')
        v_scrollbar.grid(row=0, column=1, sticky='ns')
        h_scrollbar.grid(row=1, column=0, sticky='ew')
        
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)
        
        # Привязываем двойной клик для открытия товара
        self.tree.bind("<Double-1>", self.open_product_page)
        
        # Статус бар
        self.status_var = tk.StringVar(value="Готов")
        status_bar = ttk.Label(main_frame, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W)
        status_bar.pack(fill=tk.X, pady=(5, 0))
    
    def start_parsing(self):
        """Запускает парсинг в отдельном потоке"""
        if self.is_parsing:
            messagebox.showinfo("Инфо", "Парсинг уже запущен")
            return
        
        url = self.url_entry.get().strip()
        if not url:
            messagebox.showerror("Ошибка", "Введите URL магазина Ozon")
            return
        
        self.is_parsing = True
        self.parse_button.config(state='disabled')
        self.progress_var.set("Запуск браузера...")
        self.status_var.set("Парсинг запущен")
        
        # Запускаем парсинг в отдельном потоке
        thread = threading.Thread(target=self._parse_prices_thread, args=(url,))
        thread.daemon = True
        thread.start()
    
    def _parse_prices_thread(self, url):
        """Поток для парсинга цен"""
        try:
            def progress_callback(message):
                self.root.after(0, lambda: self.progress_var.set(message))
            
            prices = self.parser.parse_shop_prices(url, progress_callback)
            
            self.root.after(0, lambda: self._parsing_complete(prices))
            
        except Exception as e:
            self.root.after(0, lambda: self._parsing_error(str(e)))
    
    def _parsing_complete(self, prices):
        """Завершение парсинга"""
        self.is_parsing = False
        self.parse_button.config(state='normal')
        self.progress_var.set(f"Парсинг завершен. Найдено {len(prices)} товаров")
        self.status_var.set(f"Готов - найдено {len(prices)} товаров")
        self.stats_var.set(f"Товаров: {len(prices)}")
        messagebox.showinfo("Успех", f"Парсинг завершен. Найдено {len(prices)} товаров")
    
    def _parsing_error(self, error_message):
        """Ошибка парсинга"""
        self.is_parsing = False
        self.parse_button.config(state='normal')
        self.progress_var.set(f"Ошибка: {error_message}")
        self.status_var.set("Ошибка парсинга")
        messagebox.showerror("Ошибка", f"Ошибка при парсинге: {error_message}")
    
    def stop_parsing(self):
        """Останавливает парсинг"""
        if self.is_parsing:
            self.parser.close_driver()
            self.is_parsing = False
            self.parse_button.config(state='normal')
            self.progress_var.set("Парсинг остановлен")
            self.status_var.set("Парсинг остановлен")
            messagebox.showinfo("Инфо", "Парсинг остановлен")
    
    def load_excel(self):
        """Загружает Excel файл с рекомендованными ценами"""
        file_path = filedialog.askopenfilename(
            title="Выберите Excel файл",
            filetypes=[("Excel files", "*.xlsx *.xls"), ("All files", "*.*")]
        )
        
        if file_path:
            try:
                df = pd.read_excel(file_path)
                # Ищем колонки с артикулами и ценами
                sku_col = None
                price_col = None
                
                for col in df.columns:
                    col_lower = str(col).lower()
                    if any(keyword in col_lower for keyword in ['артикул', 'sku', 'код']):
                        sku_col = col
                    elif any(keyword in col_lower for keyword in ['цена', 'price', 'рекомендованная']):
                        price_col = col
                
                if sku_col and price_col:
                    self.recommended_prices = {}
                    for _, row in df.iterrows():
                        sku = str(row[sku_col]).strip()
                        try:
                            price = float(row[price_col])
                            if sku and price > 0:
                                self.recommended_prices[sku] = price
                        except:
                            continue
                    
                    messagebox.showinfo("Успех", f"Загружено {len(self.recommended_prices)} рекомендованных цен")
                    self.status_var.set(f"Загружено {len(self.recommended_prices)} рекомендованных цен")
                else:
                    messagebox.showerror("Ошибка", "Не найдены колонки с артикулами и ценами. Нужны колонки: 'Артикул' и 'Цена'")
            except Exception as e:
                messagebox.showerror("Ошибка", f"Ошибка при загрузке Excel: {e}")
    
    def compare_prices(self):
        """Сравнивает цены и отображает результат"""
        if not self.parser.ozon_data:
            messagebox.showerror("Ошибка", "Сначала выполните парсинг цен Ozon")
            return
        
        if not self.recommended_prices:
            messagebox.showerror("Ошибка", "Сначала загрузите Excel с рекомендованными ценами")
            return
        
        # Очищаем таблицу
        self.clear_table()
        
        # Заполняем таблицу данными
        matched_count = 0
        below_count = 0
        
        for sku, product_data in self.parser.ozon_data.items():
            name = product_data['name']
            ozon_price = product_data['price']
            
            # Ищем рекомендованную цену по SKU
            recommended_price = self.recommended_prices.get(sku)
            
            if recommended_price is not None and ozon_price is not None:
                matched_count += 1
                status = "✅ OK" if ozon_price >= recommended_price else "❌ НИЖЕ"
                difference = ozon_price - recommended_price
                percentage = (difference / recommended_price) * 100 if recommended_price > 0 else 0
                
                if ozon_price < recommended_price:
                    below_count += 1
                    tags = ("red",)
                else:
                    tags = ("green",) if ozon_price > recommended_price else ("",)
                    
                # Вставляем данные в таблицу
                self.tree.insert("", tk.END, values=(
                    name,
                    sku,
                    f"{ozon_price:,} ₽".replace(",", " "),
                    f"{recommended_price:,} ₽".replace(",", " "),
                    status,
                    f"{difference:,} ₽".replace(",", " "),
                    f"{percentage:+.1f}%"
                ), tags=tags)
            elif ozon_price is not None:
                # Товар есть на Ozon, но нет в Excel
                self.tree.insert("", tk.END, values=(
                    name,
                    sku,
                    f"{ozon_price:,} ₽".replace(",", " "),
                    "Не найдено",
                    "⚠️ Нет в Excel",
                    "N/A",
                    "N/A"
                ), tags=("",))
        
        # Настраиваем цвета
        self.tree.tag_configure("red", background="#ffcccc")  # Красный для цен ниже
        self.tree.tag_configure("green", background="#ccffcc")  # Зеленый для цен выше
        
        self.status_var.set(f"Сравнение завершено. Совпадений: {matched_count}, Ниже рекомендованных: {below_count}")
        messagebox.showinfo("Сравнение завершено", 
                           f"Обработано товаров: {len(self.parser.ozon_data)}\n"
                           f"Найдено в Excel: {matched_count}\n"
                           f"Цены ниже рекомендованных: {below_count}")
    
    def clear_table(self):
        """Очищает таблицу"""
        for item in self.tree.get_children():
            self.tree.delete(item)
    
    def open_product_page(self, event):
        """Открывает страницу товара при двойном клике"""
        selected_item = self.tree.selection()
        if selected_item:
            sku = self.tree.item(selected_item[0])['values'][1]  # SKU находится во втором столбце
            url = f"https://www.ozon.ru/product/{sku}/"
            webbrowser.open(url)
    
    def on_closing(self):
        """Действия при закрытии приложения"""
        self.parser.close_driver()
        self.root.destroy()
if __name__ == "__main__":
    root = tk.Tk()
    app = PriceComparatorApp(root)
    root.protocol("WM_DELETE_WINDOW", app.on_closing)
    root.mainloop()