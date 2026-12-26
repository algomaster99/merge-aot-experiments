#!/usr/bin/env bash
# Runs the tests of what the workload runs, one JVM on JDK 25 per module, each writing <module>/build/test.classlist.
# A subset: Kafka's full suite takes far more than 6 h.
set -euo pipefail
cd "$(dirname "$0")/kafka"
: "${BUILD_JAVA_HOME:?set BUILD_JAVA_HOME to a JDK 17: Gradle 7.4.2 cannot run on JDK 25}"
rm -f ./*/build/test.classlist
JAVA_HOME=$BUILD_JAVA_HOME ./gradlew --no-daemon -q --continue -Pclass.list="$JAVA_HOME" -PmaxParallelForks=1 -PmaxTestRetries=0 \
  :clients:test --tests 'org.apache.kafka.clients.producer.*' --tests 'org.apache.kafka.common.record.*' \
    --tests 'org.apache.kafka.common.network.SelectorTest' --tests 'org.apache.kafka.common.network.KafkaChannelTest' \
    --tests 'org.apache.kafka.common.network.NetworkReceiveTest' --tests 'org.apache.kafka.common.requests.*' \
    --tests 'org.apache.kafka.common.protocol.*' --tests 'org.apache.kafka.common.message.*' \
    --tests 'org.apache.kafka.common.metrics.*' --tests 'org.apache.kafka.common.utils.*' \
    --tests 'org.apache.kafka.clients.NetworkClientTest' \
    --tests 'org.apache.kafka.clients.MetadataTest' --tests 'org.apache.kafka.clients.admin.KafkaAdminClientTest' \
  :core:test --tests 'kafka.log.UnifiedLogTest' --tests 'kafka.log.LocalLogTest' --tests 'kafka.log.LogLoaderTest' \
    --tests 'kafka.log.LogManagerTest' --tests 'kafka.log.LogSegmentTest' --tests 'kafka.log.LogSegmentsTest' \
    --tests 'kafka.log.LogValidatorTest' --tests 'kafka.log.OffsetIndexTest' --tests 'kafka.log.TimeIndexTest' \
    --tests 'kafka.log.ProducerStateManagerTest' --tests 'kafka.log.LogConfigTest' \
    --tests 'kafka.log.BrokerCompressionTest' --tests 'kafka.cluster.PartitionTest' \
    --tests 'kafka.server.ReplicaManagerTest' --tests 'kafka.server.KafkaApisTest' \
    --tests 'kafka.server.ProduceRequestTest' --tests 'kafka.network.SocketServerTest' --tests 'kafka.zk.KafkaZkClientTest' \
    --tests 'kafka.api.PlaintextProducerSendTest' --tests 'kafka.admin.TopicCommandTest' \
    --tests 'kafka.admin.TopicCommandIntegrationTest' \
  :trogdor:test :server-common:test
