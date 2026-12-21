#!/bin/bash
# Makes the Go and Python code from routing.proto. Run it after changing that file.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$(go env GOPATH)/bin:$PATH"
go install google.golang.org/protobuf/cmd/protoc-gen-go@v1.36.12
go install google.golang.org/grpc/cmd/protoc-gen-go-grpc@v1.6.2
protoc -I proto --go_out=. --go_opt=module=github.com/Aayush170605/SaafRoute \
  --go-grpc_out=. --go-grpc_opt=module=github.com/Aayush170605/SaafRoute proto/routing.proto
mkdir -p proto/python
.venv/bin/python -m grpc_tools.protoc -I proto --python_out=proto/python --grpc_python_out=proto/python proto/routing.proto
