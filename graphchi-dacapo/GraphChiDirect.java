import edu.cmu.graphchi.apps.ALSMatrixFactorization;
import java.io.File;
import java.io.IOException;
import java.io.PrintStream;
import java.nio.file.Files;
import org.dacapo.harness.Digest;
import org.dacapo.harness.FileDigest;
import org.dacapo.harness.TeePrintStream;

/**
 * Runs one DaCapo graphchi iteration as org.dacapo.harness.GraphChi does, but with GraphChi on the application class path
 * (the harness loads it through DacapoClassLoader, which archives do not serve).
 *
 * usage: GraphChiDirect SCRATCH STDOUT_DIGEST GRAPH SHARDS   (the last three from DaCapo's META-INF/cnf/graphchi.cnf)
 */
public final class GraphChiDirect {
  private static final String EMPTY_DIGEST = "da39a3ee5e6b4b0d3255bfef95601890afd80709";

  public static void main(String[] a) throws Exception {
    File scratch = new File(a[0]);
    Files.createDirectories(scratch.toPath());
    PrintStream stdout = System.out, stderr = System.err;
    TeePrintStream out = new TeePrintStream(stdout, new File(scratch, "stdout.log"));
    TeePrintStream err = new TeePrintStream(stderr, new File(scratch, "stderr.log"));
    out.enableOutput(true);
    err.enableOutput(true);
    System.setOut(out);
    System.setErr(err);
    long start = System.nanoTime();
    ALSMatrixFactorization.main(new String[] {a[2], a[3]});
    long ms = (System.nanoTime() - start) / 1_000_000;
    System.setOut(stdout);
    System.setErr(stderr);
    out.closeLog();
    err.closeLog();
    System.err.println("iteration_ms=" + ms);
    // The harness's validation.
    boolean valid = matches(scratch, "stdout.log", a[1]) & matches(scratch, "stderr.log", EMPTY_DIGEST);
    System.exit(valid ? 0 : 1);
  }

  private static boolean matches(File scratch, String file, String expected) throws IOException {
    String found = Digest.toString(FileDigest.get(new File(scratch, file).getPath(), true, false, scratch));
    if (!found.equals(expected)) {
      System.err.println("Digest validation failed for " + file + ", expecting " + expected + " found " + found);
    }
    return found.equals(expected);
  }
}
