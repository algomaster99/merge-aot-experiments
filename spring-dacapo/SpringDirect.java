import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.PrintStream;
import java.nio.file.Files;
import java.nio.file.Path;
import org.dacapo.harness.LatencyReporter;
import org.dacapo.spring.Client;

/**
 * Runs one DaCapo spring iteration as org.dacapo.harness.Spring does, but with petclinic and its libraries on the
 * application class path (DaCapo starts the fat jar through Spring Boot's own class loader, which archives do not
 * serve).
 *
 * usage: SpringDirect REQUESTS_FILE SCRATCH REQUESTS STRIDE   (the last two from DaCapo's META-INF/cnf/spring.cnf)
 */
public final class SpringDirect {
  public static void main(String[] a) throws Exception {
    int stride = Integer.parseInt(a[3]), threadCount = Runtime.getRuntime().availableProcessors();
    String[] requests = new String[Integer.parseInt(a[2])];
    try (BufferedReader in = Files.newBufferedReader(Path.of(a[0]))) {
      for (int i = 0; i < requests.length; i++) {
        requests[i] = in.readLine();
      }
    }
    System.setProperty("server.tomcat.basedir", new File(a[1], "tomcat").getCanonicalPath());
    System.setProperty("dacapo.timeout.dialation", "1");  // the harness's default
    Class.forName("org.dacapo.spring.Launcher");  // picks a free port and sets server.port
    org.springframework.samples.petclinic.PetClinicApplication.main(new String[0]);

    // Client checks the length and digest of each response and reports a wrong one only on stderr.
    PrintStream stderr = System.err;
    ByteArrayOutputStream errors = new ByteArrayOutputStream();
    System.setErr(new PrintStream(errors, true));
    Client.reset(requests, stride, threadCount);
    LatencyReporter.initialize(requests.length, threadCount, stride);
    long start = System.nanoTime();
    LatencyReporter.requestsStarting();
    Thread[] threads = new Thread[threadCount];
    for (int i = 0; i < threadCount; i++) {
      threads[i] = new Thread(new Client(i, new LatencyReporter(i, threadCount, requests.length, stride)));
      threads[i].start();
    }
    for (Thread t : threads) {
      t.join();
    }
    LatencyReporter.requestsFinished();
    stderr.println("iteration_ms=" + (System.nanoTime() - start) / 1_000_000);
    stderr.print(errors);
    // The server's threads would keep the JVM alive.
    System.exit(errors.size() == 0 ? 0 : 1);
  }
}
