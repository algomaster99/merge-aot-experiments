import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.PrintStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Comparator;
import java.util.stream.Stream;
import org.dacapo.harness.LatencyReporter;
import org.dacapo.harness.util.AvailablePortFinder;
import org.dacapo.tomcat.Client;
import org.dacapo.tomcat.Control;

/**
 * Runs one DaCapo tomcat iteration as org.dacapo.harness.Tomcat does, but with Tomcat on the application class path
 * (the harness loads it through DacapoClassLoader, which archives do not serve).
 *
 * usage: TomcatDirect DATA SCRATCH ITERATIONS THREAD_LIMIT   (the last two from DaCapo's META-INF/cnf/tomcat.cnf)
 */
public final class TomcatDirect {
  public static void main(String[] a) {
    PrintStream stderr = System.err;
    try {
      System.exit(run(a, stderr) ? 0 : 1);
    } catch (Throwable t) {
      t.printStackTrace(stderr);
      System.exit(1);  // Tomcat's threads would keep the JVM alive
    }
  }

  /** Returns false if the client reported a wrong response. */
  private static boolean run(String[] a, PrintStream stderr) throws Exception {
    Path home = Path.of(a[0], "dat", "tomcat");
    File scratch = new File(a[1]).getAbsoluteFile();
    Path base = scratch.toPath().resolve("tomcat");
    deleteTree(scratch.toPath());
    for (String dir : new String[] {"work", "temp", "logs"}) {
      Files.createDirectories(base.resolve(dir));
    }
    for (String dir : new String[] {"conf", "webapps/manager", "webapps/examples/jsp", "webapps/examples/WEB-INF"}) {
      copyTree(home.resolve(dir), base.resolve(dir));
    }
    int port = AvailablePortFinder.getNextAvailable(8080);
    // Clients, and Tomcat's maximum of request threads: one per CPU, at most the size's limit.
    int threadCount = Math.min(Runtime.getRuntime().availableProcessors(), Integer.parseInt(a[3]));
    System.setProperty("dacapo.tomcat.port", Integer.toString(port));
    System.setProperty("org.apache.commons.logging.Log", "org.apache.commons.logging.impl.SimpleLog");
    System.setProperty("org.apache.commons.logging.simplelog.defaultlog", "info");
    System.setProperty("catalina.home", home.toString());
    System.setProperty("catalina.base", base.toString());
    // DaCapo names this file, which does not exist; Tomcat then reads conf/catalina.properties.
    System.setProperty("catalina.config", home.resolve("catalina.properties").toUri().toURL().toExternalForm());
    System.setProperty("catalina.cl.repo", Path.of(a[0], "jar", "tomcat").toString() + File.separator + "*.jar");
    System.setProperty("dacapo.timeout.dialation", "1");  // the harness's default
    System.setProperty("dacapo.tomcat.maxthreads", Integer.toString(threadCount));

    long start = System.nanoTime();
    Control control = new Control(scratch, TomcatDirect.class.getClassLoader(), port);
    control.exec("prepare");

    // The client checks each response's status and digest and reports a wrong one only on stderr.
    ByteArrayOutputStream errors = new ByteArrayOutputStream();
    System.setErr(new PrintStream(errors, true));
    int iterations = Integer.parseInt(a[2]);
    control.exec("startIteration");
    Thread[] threads = new Thread[threadCount];
    LatencyReporter.initialize(iterations * Client.BATCH_SIZE, threadCount, Client.BATCH_SIZE);
    long requestsStart = System.nanoTime();
    LatencyReporter.requestsStarting();
    for (int i = 0; i < threadCount; i++) {
      threads[i] = new Thread(new Client(scratch, i, iterations, false, port));
      threads[i].start();
    }
    for (Thread t : threads) {
      t.join();
    }
    LatencyReporter.requestsFinished();
    long requestsEnd = System.nanoTime();
    control.exec("stopIteration");
    System.setErr(stderr);
    control.exec("cleanup");
    System.out.println("Server stopped ... iteration complete");
    stderr.println("port=" + port + " threads=" + threadCount + " requests_ms=" + (requestsEnd - requestsStart) / 1_000_000
        + " total_ms=" + (System.nanoTime() - start) / 1_000_000);
    stderr.print(errors);
    return errors.size() == 0;
  }

  private static void copyTree(Path from, Path to) throws IOException {
    try (Stream<Path> s = Files.walk(from)) {
      for (Path f : (Iterable<Path>) s::iterator) {
        Path target = to.resolve(from.relativize(f));
        if (Files.isDirectory(f)) {
          Files.createDirectories(target);
        } else {
          Files.copy(f, target);
        }
      }
    }
  }

  private static void deleteTree(Path p) throws IOException {
    if (!Files.exists(p)) {
      return;
    }
    try (Stream<Path> s = Files.walk(p)) {
      for (Path f : (Iterable<Path>) s.sorted(Comparator.reverseOrder())::iterator) {
        Files.delete(f);
      }
    }
  }
}
