IMAGE=voiceguard

.PHONY: run test serve local
run:
	docker build -t $(IMAGE) .
	docker run --rm $(IMAGE)

test:
	docker build -t $(IMAGE) .
	docker run --rm $(IMAGE) python -m pytest -q -p no:cacheprovider

serve:
	docker build -t $(IMAGE) .
	docker run --rm -p 127.0.0.1:8000:8000 $(IMAGE) python -m voiceguard serve --host 0.0.0.0 --db /tmp/vg.db

local:
	python3 -m venv .venv
	.venv/bin/pip install -q --require-hashes -r requirements.lock
	PYTHONPATH=src .venv/bin/python -m voiceguard demo
