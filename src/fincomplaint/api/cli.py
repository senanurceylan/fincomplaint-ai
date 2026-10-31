"""Yönetim komutları.

python -m fincomplaint.api.cli init-db
python -m fincomplaint.api.cli create-user <kullanıcı> <intake|expert|admin>   (token yalnızca bir kez yazdırılır)
python -m fincomplaint.api.cli check-models [models]
"""
from __future__ import annotations

import os
import sys

from .db import create_user, init_db, make_session_factory
from .engine import load_engine


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    cmd = argv[0]
    if cmd == "check-models":
        eng = load_engine(argv[1] if len(argv) > 1 else os.environ.get("FINCOMPLAINT_MODEL_DIR", "models"))
        print(f"SHA256 doğrulandı. Sürüm {eng.version}, ürün eşiği {eng.threshold}, {len(eng.products)} ürün")
        return 0
    factory = make_session_factory(os.environ["FINCOMPLAINT_DATABASE_URL"])
    if cmd == "init-db":
        init_db(factory)
        print("tablolar hazır")
        return 0
    if cmd == "create-user" and len(argv) == 3:
        init_db(factory)
        with factory() as s:
            user, token = create_user(s, argv[1], argv[2])
            s.commit()
        print(f"kullanıcı {user.username} ({user.role}) oluşturuldu. Token (bir daha gösterilmez):\n{token}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
