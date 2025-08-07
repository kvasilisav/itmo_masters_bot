## Чат-бот для магситратур ИТМО

### установка зависимостей 

```bash
pip install .
```

или 

```bash
poetry install 
```

### Парсинг 

Парсинг сайтов - bs4
Парсинг пдф учебных планов - PyPDF2

### LLM

HuggingFace API - meta-llama/Meta-Llama-3-8B-Instruct

### RAG 

Эмбеды - sentence-transformers/all-MiniLM-L6-v2
Индексы для документов - faiss

### Режим рекомендаций 

**Промпт + контекст**

При дальнейшем общении в режиме используется история диалога и учебный план

### Запуск

Парсинг и faiss индекс

```bash
poetry run python src\itmo_bot\parser.py
poetry run python -c "from src.itmo_bot.rag import RAG; rag = RAG(); rag.build_index()"
```

Запуск Бота

```bash
poetry run python main.py
```

Имя бота - @ITMO_magistr_bot
