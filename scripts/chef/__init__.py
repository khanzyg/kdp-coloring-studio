"""셰프 작업 배정과 실행을 위한 공통 모듈."""

import secrets


def new_attempt_id(task_id: str, n: int) -> str:
    """작업과 회차 뒤에 충돌 방지용 난수를 붙인다."""
    return f"att_{task_id}_{n}_{secrets.token_hex(3)}"


class ChefError(Exception):
    """셰프 오류의 기계 판별 코드와 사용자용 설명을 보관한다."""

    def __init__(self, code: str, message: str):
        """예외 문자열에도 동일한 설명을 사용한다."""
        super().__init__(message)
        self.code = code
        self.message = message
