"""Run with Python 3, PyYAML and Helm 3 from the repository root."""

import subprocess

import yaml


def render(*args):
    return subprocess.run(
        ["helm", "template", "sy", "charts/shenyu", *args],
        capture_output=True, text=True, check=True,
    ).stdout


def deployments(manifest):
    return {
        obj["metadata"]["name"]: obj["spec"]["template"]["spec"]
        for obj in yaml.safe_load_all(manifest)
        if obj and obj["kind"] == "Deployment"
    }


def check(manifest, readonly):
    pods = deployments(manifest)
    assert len(pods) == 2
    for pod in pods.values():
        container = pod["containers"][0]
        admin = container["name"] == "shenyu-admin"
        volumes = {v["name"]: v for v in pod["volumes"]}
        mounts = {m["mountPath"]: m["name"] for m in container["volumeMounts"]}
        env = {e["name"]: e.get("valueFrom") for e in container["env"]}
        if not readonly:
            assert "securityContext" not in container
            assert "tmp" not in volumes and "/tmp" not in mounts
            assert not any(env.values())
            continue
        assert container["securityContext"]["readOnlyRootFilesystem"] is True
        assert volumes[mounts["/tmp"]]["emptyDir"]["sizeLimit"] == "256Mi"
        assert env["SHENYU_SYNC_WEBSOCKET_TOKEN"] == {
            "secretKeyRef": {"name": "shenyu-sync", "key": "token"}}
        if admin:
            assert env["SHENYU_JWT_SECRETKEY"] == {
                "secretKeyRef": {"name": "shenyu-admin", "key": "signing-key"}}
        else:
            assert "SHENYU_JWT_SECRETKEY" not in env
        for init in pod.get("initContainers", []):
            assert all(m["name"] != "tmp" for m in init["volumeMounts"])


if __name__ == "__main__":
    check(render(), False)
    for db in ("h2", "mysql", "pg", "oracle"):
        settings = f"dataSource.active={db},dataSource.{db}.ip=127.0.0.1,dataSource.{db}.password=test"
        check(render("-f", "test/readonly.yaml", "--set", settings), True)
        print(db, "OK")
    for ref in ("admin.jwtSecret", "syncTokenSecret"):
        try:
            render("--set", ref + ".name=incomplete")
        except subprocess.CalledProcessError as err:
            assert ref + ".key is required" in err.stderr
        else:
            raise AssertionError(ref + " accepted a missing key")
        print(ref, "rejects missing key")
