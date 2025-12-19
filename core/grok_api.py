"""
Grok APIモジュール
X.AI Grok APIと連携して返信文を生成
"""

import requests
from typing import Dict, Optional, List, Callable


class GrokAPI:
    """Grok API連携クラス"""

    def __init__(self, api_key: str, model: str = "grok-4-fast"):
        """
        初期化

        Args:
            api_key: Grok APIキー
            model: 使用するモデル（デフォルト: grok-3-latest）
        """
        self.api_key = api_key
        self.model = model
        self.api_url = "https://api.x.ai/v1/chat/completions"
        self.headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}"
        }

    def generate_reply(
        self,
        comment_text: str,
        persona: Dict,
        context: Optional[str] = None
    ) -> Dict:
        """
        コメントに対する返信文を生成

        Args:
            comment_text: コメント本文
            persona: アカウント人物像情報
            context: 追加コンテキスト（投稿内容など）

        Returns:
            dict: 生成結果 {'success': bool, 'reply_text': str, 'error': str}
        """
        try:
            # プロンプトを構築
            system_prompt = self._build_system_prompt(persona)
            user_prompt = self._build_user_prompt(comment_text, context)

            # APIリクエスト
            payload = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                "temperature": 0.7,
                "max_tokens": 150
            }

            print(f"Grok API呼び出し中...")
            response = requests.post(
                self.api_url,
                headers=self.headers,
                json=payload,
                timeout=30
            )

            if response.status_code == 200:
                result = response.json()
                reply_text = result['choices'][0]['message']['content'].strip()
                print(f"返信生成成功: {reply_text[:50]}...")

                return {
                    'success': True,
                    'reply_text': reply_text,
                    'error': None
                }
            else:
                error_message = f"API Error {response.status_code}: {response.text}"
                print(f"Grok APIエラー: {error_message}")
                return {
                    'success': False,
                    'reply_text': None,
                    'error': error_message
                }

        except Exception as e:
            error_message = f"Exception: {str(e)}"
            print(f"返信生成エラー: {error_message}")
            return {
                'success': False,
                'reply_text': None,
                'error': error_message
            }

    def _build_system_prompt(self, persona: Dict) -> str:
        """システムプロンプトを構築"""
        persona_name = persona.get('persona_name', 'インフルエンサー')
        persona_description = persona.get('persona_description', '')
        tone = persona.get('tone', '親しみやすい')
        language_style = persona.get('language_style', '自然な日本語')
        reply_guidelines = persona.get('reply_guidelines', '')

        prompt = f"""あなたは{persona_name}として、Instagramの投稿にコメントをくれたフォロワーに返信します。

人物像:
{persona_description}

口調: {tone}
言語スタイル: {language_style}

返信ガイドライン:
{reply_guidelines}

以下の要件を守ってください:
1. 短く、簡潔な返信（1-2文）
2. 自然で親しみやすい表現
3. 相手のコメントに対して適切な反応
4. 必要に応じて絵文字を使用
5. スパムや不適切な返信は避ける
"""
        return prompt

    def _build_user_prompt(self, comment_text: str, context: Optional[str] = None) -> str:
        """ユーザープロンプトを構築"""
        prompt = f"以下のコメントに返信してください:\n\n「{comment_text}」"

        if context:
            prompt += f"\n\n投稿内容:\n{context}"

        prompt += "\n\n返信文のみを出力してください（説明不要）。"
        return prompt

    def generate_bulk_replies(
        self,
        comments: List[Dict],
        persona: Dict,
        callback: Optional[Callable] = None
    ) -> List[Dict]:
        """
        複数のコメントに対して一括で返信文を生成

        Args:
            comments: コメントリスト
            persona: アカウント人物像情報
            callback: 進捗報告用コールバック関数
        """
        import time

        results = []
        total = len(comments)

        for i, comment in enumerate(comments, 1):
            if callback:
                callback(f"[{i}/{total}] 返信生成中... (コメント: {comment.get('comment_text', '')[:30]}...)")

            comment_text = comment.get('comment_text', '')
            post_caption = comment.get('post_caption', '')

            result = self.generate_reply(
                comment_text=comment_text,
                persona=persona,
                context=post_caption if post_caption else None
            )

            results.append({
                'comment_id': comment.get('comment_id'),
                'success': result['success'],
                'reply_text': result['reply_text'],
                'error': result['error']
            })

            # APIレート制限対策
            if i < total:
                time.sleep(1)

        return results

    def test_connection(self) -> bool:
        """API接続テスト"""
        try:
            payload = {
                "model": self.model,
                "messages": [{"role": "user", "content": "Hello"}],
                "max_tokens": 10
            }

            response = requests.post(
                self.api_url,
                headers=self.headers,
                json=payload,
                timeout=10
            )

            if response.status_code == 200:
                print("Grok API接続成功")
                return True
            else:
                print(f"Grok API接続失敗: {response.status_code} - {response.text}")
                return False

        except Exception as e:
            print(f"Grok API接続エラー: {e}")
            return False
