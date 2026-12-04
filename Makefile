.PHONY: install test run benchmark docker-build docker-run clean

PYTHON ?= python
IMAGE_NAME ?= yubi-portfolio-agent

install:
	$(PYTHON) -m pip install --no-cache-dir -r requirements.txt

test:
	$(PYTHON) -m pytest -v

run:
	$(PYTHON) -m src.main --accounts 50 --days 504 --seed 42

benchmark:
	$(PYTHON) -m src.main --accounts 50 --days 504 --seed 42 --adversarial

docker-build:
	docker build -t $(IMAGE_NAME) .

docker-run: docker-build
	docker run --rm $(IMAGE_NAME)

clean:
	rm -rf .pytest_cache __pycache__ artifacts
