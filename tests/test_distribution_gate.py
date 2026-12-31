"""Artifact validation catches missing, changed or extra files before publication."""
import io
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import verify_distribution as gate


class DistributionGateTests(unittest.TestCase):
    def test_complete_and_tampered_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tracked = gate.TOP | {"toolslice/__init__.py", "examples/fixture.json", "docs/projection-flow.png", "skills/toolslice/SKILL.md"}
            files = {name: name.encode() for name in tracked}
            for name, content in files.items():
                p = root / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(content)
            wheel, sdist = root/"pkg.whl", root/"pkg.tar.gz"
            metadata = (b'Name: toolslice\nVersion: 0.4.0.dev0\nProvides-Extra: tokens\n'
                        b'Requires-Dist: tiktoken>=0.7; extra == "tokens"\n\n')
            wheel_files = {"toolslice/__init__.py": files["toolslice/__init__.py"],
                           "toolslice-0.4.0.dev0.dist-info/METADATA":metadata,
                           "toolslice-0.4.0.dev0.dist-info/licenses/LICENSE": files["LICENSE"]}
            for name in gate.WHEEL_METADATA - {"METADATA", "licenses/LICENSE"}:
                wheel_files["toolslice-0.4.0.dev0.dist-info/"+name] = b"metadata"
            source_files = {**files,"PKG-INFO":metadata}

            def write(source, packaged):
                with tarfile.open(sdist,"w:gz") as ar:
                    for name, content in source.items():
                        info=tarfile.TarInfo("toolslice-dev/"+name)
                        info.size=len(content)
                        ar.addfile(info,io.BytesIO(content))
                with zipfile.ZipFile(wheel,"w") as ar:
                    for name, content in packaged.items():
                        ar.writestr(name,content)

            with patch.object(gate,"ROOT",root), patch.object(gate,"tracked_files",return_value=tracked):
                write(source_files,wheel_files)
                self.assertEqual(gate.verify(wheel,sdist),(len(tracked),1))
                missing=dict(source_files); del missing["examples/fixture.json"]
                missing_runtime = dict(wheel_files); del missing_runtime["toolslice/__init__.py"]
                missing_metadata = dict(wheel_files); del missing_metadata["toolslice-0.4.0.dev0.dist-info/RECORD"]
                for source, packaged, pattern in (
                    (source_files,missing_runtime,"missing runtime file"),
                    (source_files,missing_metadata,"metadata file missing"),
                    (missing,wheel_files,"missing tracked file"),
                    ({**source_files,"docs/projection-flow.png":b"changed"},wheel_files,"differs from checkout"),
                    ({**source_files,"examples/untracked.json":b"sensitive"},wheel_files,"unexpected file"),
                    (source_files,{**wheel_files,"toolslice/__init__.py":b"changed"},"differs from checkout"),
                    (source_files,{**wheel_files,"private.json":b"sensitive"},"unexpected file"),
                    (source_files,{**wheel_files,"toolslice-0.4.0.dev0.dist-info/METADATA":
                                  metadata.replace(b"\n\n",b"\nRequires-Dist: extra\n\n")},"runtime dependency or tokenizer extra"),
                    (source_files,{**wheel_files,"toolslice-0.4.0.dev0.dist-info/METADATA":
                                  metadata.replace(b'; extra == "tokens"',b'')},"runtime dependency or tokenizer extra"),
                    (source_files,{**wheel_files,"toolslice-0.4.0.dev0.dist-info/METADATA":
                                  metadata.replace(b"Version: 0.4.0.dev0",b"Version: 9.9.9")},"versions differ"),
                ):
                    write(source,packaged)
                    with self.assertRaisesRegex(ValueError,pattern):
                        gate.verify(wheel,sdist)
