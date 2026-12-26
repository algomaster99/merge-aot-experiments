import java.io.File;
import java.io.IOException;
import java.io.PrintStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Comparator;
import java.util.List;
import java.util.stream.Stream;
import org.dacapo.harness.Digest;
import org.dacapo.harness.FileDigest;
import org.dacapo.harness.LatencyReporter;
import org.dacapo.harness.TeePrintStream;
import org.dacapo.kafka.Launcher;

/**
 * Runs one DaCapo kafka iteration as org.dacapo.harness.Kafka does, but with Kafka and its libraries on the application
 * class path (the harness loads them through DacapoClassLoader, which archives do not serve): ZooKeeper, a broker and
 * a Trogdor agent that sends the messages, all in this JVM.
 *
 * usage: KafkaDirect DATA SPEC MESSAGES STDOUT_DIGEST   (the last three from DaCapo's META-INF/cnf/kafka.cnf)
 */
public final class KafkaDirect {
  private static final String EMPTY_DIGEST = "da39a3ee5e6b4b0d3255bfef95601890afd80709";

  public static void main(String[] a) {
    boolean valid = false;
    try {
      valid = run(a);
    } catch (Throwable t) {
      t.printStackTrace();
    }
    // As in the harness, Kafka's shutdown hooks stop the broker; ZooKeeper's threads would keep the JVM alive.
    System.exit(valid ? 0 : 1);
  }

  private static boolean run(String[] a) throws Exception {
    // DaCapo's server.properties and zookeeper.properties name this directory; a new one drops the last run's topics.
    File scratch = new File("scratch"), data = new File(a[0]);
    deleteTree(scratch.toPath());
    Files.createDirectories(scratch.toPath());
    System.setProperty("java.util.logging.config.file", new File(data, "dat/logging.properties").getPath());

    PrintStream stdout = System.out, stderr = System.err;
    TeePrintStream out = new TeePrintStream(stdout, new File(scratch, "stdout.log"));
    TeePrintStream err = new TeePrintStream(stderr, new File(scratch, "stderr.log"));
    out.enableOutput(true);
    err.enableOutput(true);
    // Set before log4j starts, so that errors Kafka logs, such as a failed send, fail the validation too.
    System.setErr(err);
    Launcher launcher = new Launcher(scratch, new File(data, "dat/kafka"), new String[] {a[1], a[2]});
    launcher.launching();

    long start = System.nanoTime();
    System.setOut(out);
    LatencyReporter.initialize(Integer.parseInt(a[2]), 1, 100);
    System.setProperty("TaskState", "Waiting");
    launcher.performIteration();
    System.setOut(stdout);
    out.closeLog();
    err.closeLog();
    stderr.println("iteration_ms=" + (System.nanoTime() - start) / 1_000_000);

    // The harness's validation: the progress reached 100% and nothing was printed to stderr.
    boolean valid = matches(scratch, "stdout.log", a[3]) & matches(scratch, "stderr.log", EMPTY_DIGEST);
    launcher.shutdown();
    return valid;
  }

  private static boolean matches(File scratch, String file, String expected) throws IOException {
    String found = Digest.toString(FileDigest.get(new File(scratch, file).getPath(), true, false, scratch));
    if (!found.equals(expected)) {
      System.err.println("Digest validation failed for " + file + ", expecting " + expected + " found " + found);
    }
    return found.equals(expected);
  }

  private static void deleteTree(Path root) throws IOException {
    if (Files.exists(root)) {
      List<Path> paths;
      try (Stream<Path> s = Files.walk(root)) {
        paths = s.sorted(Comparator.reverseOrder()).toList();
      }
      for (Path p : paths) {
        Files.delete(p);
      }
    }
  }
}
