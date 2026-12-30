# shenyu-helm-chart

## English

[Apache/ShenYu](https://shenyu.apache.org/docs/index/) is an asynchronous, high-performance, cross-language, responsive API gateway.

Helm installation documentation is available on the official website [Helm Deployment](https://shenyu.apache.org/helm/index/).

## 简体中文

[Apache/ShenYu](https://shenyu.apache.org/zh/docs/index) 是一个异步的，高性能的，跨语言的，响应式的 API 网关。

Helm 安装文档详见官网 [Helm 部署](https://shenyu.apache.org/zh/helm/index)。

## Read-only application containers

Chart 0.6.4 retains the 2.5.1 defaults. The [read-only example](../../test/readonly.yaml)
was tested on Kubernetes 1.32.2 with the Apache ShenYu 2.7.2 Admin and Bootstrap
release archives built with the v2.7.2 distribution Dockerfiles. Use images built
from the same release in your registry. The example runs one Admin with an
in-memory H2 database and two gateways. Use a persistent database for production.

Create two Secrets in the release namespace. Supply files from your secret store
without trailing newlines. Only Admin needs the signing key. The gateways and
Admin must share the WebSocket token.

```sh
# Run from the repository root with a dedicated Kubernetes context.
kubectl create secret generic shenyu-admin --from-file=signing-key="$JWT_FILE"
kubectl create secret generic shenyu-sync --from-file=token="$SYNC_FILE"
helm upgrade --install sy charts/shenyu -f test/readonly.yaml \
  --set admin.image="$ADMIN_IMAGE_REPOSITORY" \
  --set bootstrap.image="$BOOTSTRAP_IMAGE_REPOSITORY" --wait
kubectl get pods
```

Set `admin.securityContext` and `bootstrap.securityContext` independently.
Setting `readOnlyRootFilesystem: true` mounts a writable `emptyDir` at
`/tmp`, bounded by that component's `tmpSizeLimit` (default `256Mi`).
These settings apply to the application containers. External database driver
init containers have their own mounts. Each application also accepts an
`imagePullPolicy`. The default remains Always for Admin and Kubernetes'
image-tag default for Bootstrap.

The optional `admin.jwtSecret` and `syncTokenSecret` references each require
both `name` and `key`. Restart the affected pods after rotating Secret values
or changing mounted ConfigMap files. A missing Secret or key prevents container
creation. A mismatched sync token prevents initial readiness. Check
`/actuator/health` on Admin and both `/actuator/health/readiness` and
`/actuator/health/liveness` on Bootstrap for JSON status `UP`. The example
includes `websocketSync` in readiness and disables the unused H2 mail check.

Run `python3 test/readonly.py` from the repository root with Helm 3 and PyYAML
to verify default rendering, Secret references and all four database layouts.
