"""One bounded PaddleOCR-VL process per page, using local model directories."""

import json
import sys
from pathlib import Path


def main():
    # Environment, including telemetry suppression, is set before this process
    # starts. Imports that initialize runtimes must stay inside this function.
    import paddlex
    import yaml
    from paddleocr import PaddleOCRVL

    request_path = Path(sys.argv[1])
    request = json.loads(request_path.read_text())
    config_path = Path(paddlex.__file__).parent / "configs/pipelines/PaddleOCR-VL-1.6.yaml"
    config = yaml.safe_load(config_path.read_text())
    recognition = config["SubModules"]["VLRecognition"]
    recognition["engine"] = "transformers"
    recognition["engine_config"] = {
        "transformers": {
            "dtype": "bfloat16",
            "device_type": "cpu",
            "model_kwargs": {"local_files_only": True},
        }
    }
    recognition["batch_size"] = 1
    config["use_queues"] = False
    pipeline = PaddleOCRVL(
        pipeline_version="v1.6",
        device="cpu",
        cpu_threads=4,
        layout_detection_model_dir=request["layout_model"],
        vl_rec_model_dir=request["vision_model"],
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_chart_recognition=False,
        paddlex_config=config,
    )
    folder = Path(request["output"])
    folder.mkdir(exist_ok=True)
    count = 0
    for result in pipeline.predict(request["image"], max_new_tokens=request["max_new_tokens"]):
        result.save_to_json(str(folder))
        result.save_to_markdown(str(folder))
        count += 1
    if count != 1:
        raise RuntimeError(f"Expected one page result, received {count}")


if __name__ == "__main__":
    main()
