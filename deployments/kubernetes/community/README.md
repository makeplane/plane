# Helm Chart: Plane Community

Click on the below link to access the helm chart instructions.

[![Artifact Hub](https://img.shields.io/endpoint?url=https://artifacthub.io/badge/repository/makeplane)](https://artifacthub.io/packages/helm/makeplane/plane-ce)

Quick install:

```bash
helm repo add makeplane https://helm.plane.so/
helm repo update
helm install plane makeplane/plane-ce --namespace plane-ce --create-namespace
```

Open `/god-mode` to create the instance admin. The form asks for a setup token, which the API writes to its log at each start until setup is done:

```bash
kubectl logs --namespace plane-ce deployment/plane-api-wl | grep "Setup token"
```

See the [Kubernetes self-hosting guide](https://developers.plane.so/self-hosting/methods/kubernetes) for the values you need to set (domain, ingress, external services).
