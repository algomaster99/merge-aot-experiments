import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

import net.sourceforge.pmd.PMD;
import net.sourceforge.pmd.cli.PMDCommandLineInterface;
import org.dacapo.harness.Digest;
import org.dacapo.harness.FileDigest;

/**
 * Runs one DaCapo pmd iteration as org.dacapo.harness.Pmd does, but with PMD on the application class path (the harness
 * loads it through DacapoClassLoader, which archives do not serve), and checks the report as the harness does.
 *
 * usage: PmdDirect SCRATCH DIGEST ARGS...
 * ARGS are the size's arguments from DaCapo's META-INF/cnf/pmd.cnf without -t and -r; one thread per CPU, as its
 * per_cpu thread model. DIGEST is the digest pmd.cnf gives for the size's sorted report.
 */
public final class PmdDirect {
  public static void main(String[] a) throws Exception {
    File scratch = new File(a[0]);
    Path report = scratch.toPath().resolve("pmd-report.txt");
    Files.createDirectories(scratch.toPath());
    Files.deleteIfExists(report);

    // Pmd's constructor
    System.setProperty("javax.xml.parsers.DocumentBuilderFactory", "org.apache.xerces.jaxp.DocumentBuilderFactoryImpl");
    System.setProperty(PMDCommandLineInterface.NO_EXIT_AFTER_RUN, "true");

    int n = a.length - 2;
    String[] args = Arrays.copyOfRange(a, 2, a.length + 4);
    args[n] = "-t";
    args[n + 1] = Integer.toString(Runtime.getRuntime().availableProcessors());
    args[n + 2] = "-r";
    args[n + 3] = report.toString();

    // Pmd.iterate
    long start = System.nanoTime();
    PMD.main(args);
    System.err.println("iteration_ms=" + (System.nanoTime() - start) / 1_000_000);

    // Pmd.validate
    int lines = sort(report);
    String digest = Digest.toString(FileDigest.get(report.toString(), true, false, scratch));
    System.out.println("report: " + lines + " lines, digest " + digest);
    if (!digest.equals(a[1])) {
      System.err.println("wrong report: expected digest " + a[1]);
      System.exit(1);
    }
  }

  /** Sorts the report, whose order depends on the threads, and returns its line count. */
  private static int sort(Path report) throws IOException {
    List<String> lines = Files.readAllLines(report);
    Collections.sort(lines);
    Files.write(report, lines);
    return lines.size();
  }
}
