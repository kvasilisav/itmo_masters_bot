import faiss
import numpy as np
from sentence_transformers import SentenceTransformer
import json
import os
from src.itmo_bot.utils import load_config, load_all_programs_data

class RAG:
    def __init__(self):
        self.config = load_config('config/config.yaml')['rag']
        self.embedding_model = SentenceTransformer(self.config['embedding_model'])
        self.index_file = self.config['index_file']
        self.context_window = self.config['context_window']
        self.documents = []
        self.doc_metadata = [] # Храним метаданные (например, тип документа)
        self.index = None
        self._load_or_build_index()

    def _load_or_build_index(self):
        if os.path.exists(self.index_file):
            self.index = faiss.read_index(self.index_file)
            # Перезагружаем документы и метаданные
            self._load_documents_and_metadata()
        else:
            self.build_index()

    def _load_documents_and_metadata(self):
        """Загружает документы и их метаданные из JSON файлов для индекса."""
        self.documents = []
        self.doc_metadata = []
        programs_data = load_all_programs_data()
        for program_name, data in programs_data.items():
            # 1. Полный текст как основной документ
            full_text = data.get('full_text', '')
            if full_text and len(full_text) > 100:
                 self.documents.append(full_text)
                 self.doc_metadata.append({
                     'program': program_name,
                     'type': 'full_text',
                     'title': data.get('title', ''),
                     'url': data.get('url', '')
                 })

            # 2. Добавляем ключевые разделы как отдельные "документы" с метаданными
            key_sections = ['about', 'career', 'reviews', 'team', 'faq', 'scholarships']
            for section in key_sections:
                section_text = data.get(section, '')
                if isinstance(section_text, str) and len(section_text) > 100: # Только если это строка и достаточно длинная
                    self.documents.append(section_text)
                    self.doc_metadata.append({
                        'program': program_name,
                        'type': section,
                        'title': data.get('title', ''),
                        'url': data.get('url', '')
                    })
                elif isinstance(section_text, list) and section_text: # Если это список (например, отзывы)
                    # Объединяем элементы списка в один текст
                    combined_text = ""
                    if section == 'reviews':
                        combined_text = " | ".join([f"{r.get('author', 'Аноним')} ({r.get('year', '')}): {r.get('text', '')}" for r in section_text])
                    elif section == 'team':
                         combined_text = "; ".join([f"{t.get('name', '')}: {t.get('details', '')}" for t in section_text])
                    
                    if combined_text:
                        self.documents.append(combined_text)
                        self.doc_metadata.append({
                            'program': program_name,
                            'type': section,
                            'title': data.get('title', ''),
                            'url': data.get('url', '')
                        })

    def build_index(self):
        """Строит FAISS индекс на основе загруженных документов."""
        self._load_documents_and_metadata()
        if not self.documents:
            print("Нет документов для построения индекса.")
            return
        print(f"Строю индекс для {len(self.documents)} документов...")
        embeddings = self.embedding_model.encode(self.documents)
        dimension = embeddings.shape[1]
        self.index = faiss.IndexFlatL2(dimension)
        self.index.add(np.array(embeddings).astype('float32'))
        faiss.write_index(self.index, self.index_file)
        print("Индекс успешно построен и сохранен.")

    def retrieve_context(self, query, k=5):
        """
        Извлекает релевантный контекст для запроса.
        Возвращает кортеж: (основной_контекст_строка, флаг_релевантности)
        """
        if self.index is None or not self.documents:
            return ("", False)

        query_embedding = self.embedding_model.encode([query])
        distances, indices = self.index.search(np.array(query_embedding).astype('float32'), k)

        contexts = []
        min_distance = float('inf')
        found_relevant = False
        
        # Порог релевантности из конфига
        relevance_threshold = load_config('config/config.yaml')['model'].get('relevance_threshold', 1.0)

        print(f"Поиск по запросу: '{query}'")
        for i, idx in enumerate(indices[0]):
            if idx < len(self.documents):
                distance = distances[0][i]
                min_distance = min(min_distance, distance)
                doc_text = self.documents[idx]
                metadata = self.doc_metadata[idx] if idx < len(self.doc_metadata) else {}
                
                print(f"  Найден документ (индекс {idx}, расстояние {distance:.4f}, тип {metadata.get('type', 'N/A')}): {metadata.get('title', 'Без названия')}")
                
                # Если расстояние ниже порога, считаем релевантным
                if distance < relevance_threshold:
                    found_relevant = True
                    # Добавляем метаданные в контекст для лучшего понимания модели
                    context_header = f"[Документ: {metadata.get('title', 'N/A')} (Тип: {metadata.get('type', 'N/A')}, Программа: {metadata.get('program', 'N/A')})]\n"
                    # Ограничиваем длину контекста
                    doc_snippet = doc_text[:self.context_window]
                    contexts.append(context_header + doc_snippet)
        
        final_context = "\n\n---\n\n".join(contexts) if contexts else ""
        print(f"Минимальное расстояние: {min_distance:.4f}, Релевантен: {found_relevant}")
        return (final_context, found_relevant)
