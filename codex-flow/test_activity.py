# Modified for Codex Compass 3D: cover scoped authorization and supervision behavior.
"""Command strings are synthetic hook inputs. Nothing is executed."""
from pathlib import Path
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from activity import features


def command(value, when="PreToolUse"):
    return features(dict(hook_event_name=when, tool_name="Bash", tool_input={"command": value}))


def note(text):
    return features(dict(hook_event_name="note", prompt=text))


class Activity(unittest.TestCase):
    def test_compound_entries_and_new_internal_commands(self):
        for entry in ("train_eval", "train_and_test", "check_and_train", "evaluate_train"):
            self.assertEqual(command("python " + entry + ".py")["family"], "train", entry)
        self.assertEqual(command("python train_and_deploy.py")["family"], "mixed")
        self.assertEqual(command("python evaluate_and_batch_generate.py")["family"], "bulk")
        self.assertFalse(command("python test_train.py")["high"])
        for op in ("mainline", "change", "workspace"):
            self.assertEqual(command("python codex-flow/flow.py " + op)["kind"], "internal")

    def test_script_and_note_signals(self):
        for script, text, kind in [
                ("check_quality", "排查纹理问题", "investigate"),
                ("detect", "引入特征检测", "detect"),
                ("detector_v3", "替换检测模型", "detect"),
                ("run_sam", "改用图像分割", "segment"),
                ("prepare_dataset", "准备训练集", "dataset"),
                ("train", "开始训练模型", "train")]:
            with self.subTest(script=script):
                cmd = "python " + script + ".py"
                a = command(cmd)
                self.assertEqual(a, command(cmd, "PostToolUse"))
                self.assertEqual(a, note(text))
                self.assertEqual(a["kind"], kind)
                self.assertEqual(a["high"], kind in ("dataset", "train"))

    def test_bilingual_action_notes_match_entry_points(self):
        for family, script, zh, en in [
                ("investigate", "hand_diagnosis", "诊断手部问题", "Diagnosed hand defects."),
                ("investigate", "investigate", "调查成图问题", "We investigated the output."),
                ("detect", "hand_detection", "引入手部检测", "Added hand detection."),
                ("segment", "hand_segmentation", "切换到手部分割", "Switched to hand segmentation."),
                ("dataset", "prepare_dataset", "准备训练集", "Prepared a training dataset."),
                ("train", "train_model", "开始训练模型", "I started training the model."),
                ("train", "fine_tune", "微调网络", "Fine-tuned the network."),
                ("deploy", "deployment", "部署到生产", "Deployed the service to production."),
                ("bulk", "batch_generation", "批量生成图像", "Generated images in batches."),
                ("evaluate", "evaluate", "评测样本", "Evaluated the samples.")]:
            with self.subTest(en=en):
                action = command("python hands/" + script + ".py")
                self.assertEqual(action["family"], family)
                self.assertEqual(note(en), action)
                self.assertEqual(note(zh), action)
        self.assertEqual(note("Investigated the defect. Trained a new model.")["kind"], "train")
        self.assertEqual(note("Trained the model. Deployed it.")["family"], "mixed")
        self.assertEqual(note("Trained a model and deployed it.")["family"], "mixed")

    def test_mentions_non_actions_and_transport_are_not_model_training(self):
        for text in ("I did not train the model.", "Training was skipped.", "Don't deploy!",
                     "We will prepare a training dataset.", "Read the training guide.",
                     "Training script unit tests passed.", "Planned deployment.", "Train now?",
                     "Training data is ready.", "We discussed hand detection.", "Next: segmentation.",
                     "Did not train, deploy or render batches.", "Tested hand detection."):
            self.assertEqual(note(text)["kind"], "unknown", text)
        for entry in ("train_schedule.py", "train-timetable.py", "train_times.py",
                      "constrain.py", "restrain.py", "test_train.py", "deployment_status.py"):
            self.assertFalse(command("python " + entry)["high"], entry)
        for value in ("python train_model_schedule.py", "python train.py --input train_schedule.py",
                      "python train_schedule.py && python train.py"):
            self.assertEqual(command(value)["kind"], "train", value)

    def test_launchers_and_chained_commands(self):
        for value, kind in [
                (r"& 'C:\Program Files\python.exe' -I -X utf8 .\scripts\train_model.py", "train"),
                ("echo 'read'; python3 -m models.fine_tune", "train"),
                ("git diff && CUDA_VISIBLE_DEVICES=1 uv run python tools/build-dataset.py", "dataset"),
                ("torchrun --nproc-per-node 2 ./models/train.py", "train"),
                ("python3 -m torch.distributed.run run_train.py", "train"),
                ("accelerate launch train_lora.py", "train"),
                (["pwsh.exe", "-NoProfile", "-Command", "Get-Location; & .\\deploy.ps1"], "costly"),
                (["bash", "-lc", "cd model && ./pretrain.sh | tee run.log"], "train"),
                ("python train.py --help\npython train.py", "train"),
                ("cat <<'EOF'\npython train.py\nEOF\npython build_training_data.py", "dataset"),
                ("python run_batch.py --all", "costly"),
                ("python batch_render.py", "costly"),
                ("kubectl apply -f app.yaml", "costly"),
                ("npm run deploy", "costly")]:
            with self.subTest(value=value):
                a = command(value)
                self.assertEqual(a["kind"], kind)
                self.assertTrue(a["high"])
                self.assertFalse(a["batch"])

    def test_no_execution_from_text_paths_and_test_targets(self):
        for cmd in ["Write-Output '准备训练集'", "Write-Host 'x; python train.py'",
                    "echo 'deployment && python train.py'", "Get-Content train.py",
                    "git diff -- train.py", "rg 'train' scripts", "cat ./train.py",
                    "python -c \"print('train.py')\"", "python train.py --help",
                    "python train.py --dry-run", "python test_train.py", "pytest train.py",
                    "python -m unittest tests.test_deploy", "python training/report.py",
                    "python demo.py --path deploy.sh", "python compile_training_docs.py",
                    "python prepare_data.py", "python read_training_data.py", "python train.py -h",
                    "python -m py_compile train.py", "python -m pytest -k train",
                    "kubectl apply --dry-run=client -f test.yaml", "cat a # python train.py",
                    "cat <<'EOF'\npython train.py\nEOF", "@'\npython train.py\n'@ | Write-Host"]:
            with self.subTest(cmd=cmd):
                self.assertFalse(command(cmd)["high"])
        for text in ["本阶段不训练模型", "阅读训练模型说明", "训练模型的测试通过",
                     "计划部署", "准备训练集的文档", "加载预训练模型", "训练模型未执行"]:
            self.assertFalse(note(text)["high"], text)

    def test_maintenance_is_scoped_to_invocation(self):
        flow = 'python -B -X utf8 codex-flow/flow.py --key A note "训练模型"'
        self.assertEqual(command(flow)["kind"], "internal")
        self.assertEqual(command("python codex-flow/flow.py watch status")["kind"], "internal")
        self.assertEqual(command(flow + " && python train.py")["kind"], "train")
        self.assertEqual(command("python train.py --input flow.py")["kind"], "train")
        self.assertEqual(command("cat codex-flow/flow.py")["kind"], "inspect")
        self.assertNotEqual(command(flow + "; Get-Location")["kind"], "internal")
        self.assertNotEqual(command("python flow.py train")["kind"], "internal")
        for args in ("--lang en watch", "--lang zh --key A note '已训练模型'",
                     "--key=A --lang=auto note 'Trained the model.'"):
            invocation = "python codex-flow/flow.py " + args
            self.assertEqual(command(invocation)["kind"], "internal")
            self.assertEqual(command(invocation + "; python train.py")["kind"], "train")
        self.assertNotEqual(command("python flow.py --lang en train")["kind"], "internal")

    def test_multiple_costly_families_are_not_covered_by_a_single_grant(self):
        for cmd in ("npm run deploy && python train.py", "python train.py; ./deploy.sh",
                    "python prepare_dataset.py | python train.py"):
            self.assertEqual(command(cmd)["family"], "mixed")
            self.assertTrue(command(cmd)["high"])
        self.assertEqual(note("训练模型，部署到生产")["family"], "mixed")
        self.assertEqual(command("python train.py; python train.py")["family"], "train")

    def test_explicit_targets_only(self):
        a = command("python evaluate_sample.py --sample 'private sample' --token sensitive")
        self.assertTrue(a["batch"])
        self.assertRegex(a["variant"], "^[0-9a-f]{16}$")
        self.assertEqual(set(a), {"kind", "family", "high", "batch", "variant"})
        self.assertNotIn("private", str(a))
        self.assertNotIn("sensitive", str(a))
        self.assertEqual(a, command(["python", "other/evaluate.py", "--sample=private sample"]))
        self.assertNotEqual(a["variant"], command("python evaluate.py --sample=2")["variant"])
        for cmd in ["pytest tests/test_source.py::test_1", "python -m unittest tests.test_mod",
                    "python eval.py --sample-id 12", "pytest -k test_one"]:
            self.assertTrue(command(cmd)["batch"], cmd)
        for cmd in ["pytest", "python train.py --sample=2", "python run.py --sample=2",
                    "python evaluate.py --token PRIVATE", "python evaluate.py --sample --verbose",
                    "python evaluate.py --sample=1 && python something.py",
                    "python evaluate.py --sample=2; python detect.py", "echo --sample=1"]:
            self.assertFalse(command(cmd)["batch"], cmd)
            self.assertEqual(command(cmd)["variant"], "")

    def test_paths_patches_and_noncommands(self):
        patch = "*** Begin Patch\n*** Update File: train.py\n+python train.py\n*** End Patch"
        for tool in ("apply_patch", "Write", "Edit", "Read"):
            a = features(dict(tool_name=tool, tool_input={"file_path": "train.py", "command": patch}))
            self.assertEqual(a["kind"], "inspect" if tool == "Read" else "edit")
        self.assertEqual(command(patch)["kind"], "edit")
        for bad in [None, 42, [], {}, [123], {"cmd": [False]}]:
            self.assertEqual(features(dict(tool_input=bad))["kind"], "unknown")
        self.assertEqual(features(dict(hook_event_name="UserPromptSubmit", prompt="训练模型"))["kind"],
                         "unknown")


if __name__ == "__main__":
    unittest.main()
