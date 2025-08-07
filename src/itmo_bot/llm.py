import os
from huggingface_hub import InferenceClient
from src.itmo_bot.utils import load_config

class LLM:
    def __init__(self):
        config = load_config('config/config.yaml')['model']
        self.model_name = config['name']
        self.api_key = os.getenv("HUGGING_FACE_API_KEY")

        self.client = InferenceClient(model=self.model_name, api_key=self.api_key)

        self.generation_params = {
            "max_new_tokens": config.get('max_new_tokens', 512),
            "temperature": config.get('temperature', 0.7),
            "top_p": config.get('top_p', 0.95),
            "top_k": config.get('top_k', 40),
        }

    def generate_response(self, prompt: str) -> str:
        """
        Генерирует ответ на основе текстового запроса 
        """
        try:
            messages = [{"role": "user", "content": prompt}]
            response = self.client.chat_completion(
                messages=messages
            )
            
            print(response)
            if hasattr(response, 'choices') and response.choices:
                 generated_text = response.choices[0].message.content
            else:
                generated_text = getattr(response, 'generated_text', str(response))
                
            return generated_text

        except Exception as e:
            raise Exception(f"Ошибка запроса к модели {self.model_name}: {e}") from e