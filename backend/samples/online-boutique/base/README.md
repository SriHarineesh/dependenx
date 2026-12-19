# Online Boutique (real code, trimmed copy)

This folder is a trimmed copy of Google's open-source **Online Boutique** microservices demo
(https://github.com/GoogleCloudPlatform/microservices-demo, commit a90a1c8, Apache License 2.0,
see LICENSE). Eleven services in Go, C#, Node.js, Python and Java talk to each other over gRPC.

Only the source files, `.proto` contracts, Dockerfiles and Kubernetes manifests are kept.
Generated gRPC code, static web assets and lock files were left out to keep the copy small.
DependenX reads these files as text and never builds or runs them.
