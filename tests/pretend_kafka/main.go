// A pretend Kafka on this computer. The Python tests use it when no real one is given to them.
//
//	go run ./tests/pretend_kafka 19094 /tmp/some-folder
//
// The folder keeps the messages, so it can be stopped and started again like a real one.
package main

import (
	"fmt"
	"os"
	"os/signal"
	"strconv"
	"syscall"

	"github.com/twmb/franz-go/pkg/kfake"
)

func main() {
	if len(os.Args) != 3 {
		fmt.Fprintln(os.Stderr, "Use: pretend_kafka <port> <folder>")
		os.Exit(2)
	}
	port, err := strconv.Atoi(os.Args[1])
	if err != nil {
		panic(err)
	}
	kafka, err := kfake.NewCluster(kfake.NumBrokers(1), kfake.Ports(port), kfake.DataDir(os.Args[2]))
	if err != nil {
		panic(err)
	}
	stop := make(chan os.Signal, 1)
	signal.Notify(stop, os.Interrupt, syscall.SIGTERM)
	fmt.Println("pretend Kafka is ready at", kafka.ListenAddrs())
	<-stop
	kafka.Close()
}
