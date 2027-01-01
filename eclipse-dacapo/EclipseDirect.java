import java.io.File;
import java.io.PrintStream;
import java.nio.file.Path;
import java.util.stream.Stream;
import org.dacapo.harness.Digest;
import org.dacapo.harness.FileDigest;
import org.dacapo.harness.TeePrintStream;
import org.eclipse.core.runtime.adaptor.EclipseStarter;

/**
 * Runs one DaCapo eclipse iteration as org.dacapo.harness.Eclipse does, but with the bundles' classes on the application
 * class path (the harness loads Equinox through DacapoClassLoader, and Equinox each bundle through a loader of its own).
 *
 * usage: EclipseDirect DATA SCRATCH WORKSPACE STDOUT_DIGEST ARG...
 * WORKSPACE: default or large, the zip of sources to unpack; the digest and ARGs are from DaCapo's eclipse.cnf.
 */
public final class EclipseDirect {
  public static void main(String[] a) {
    boolean valid = false;
    try {
      valid = run(a);
    } catch (Throwable t) {
      t.printStackTrace();
    }
    System.exit(valid ? 0 : 1);
  }

  private static boolean run(String[] a) throws Exception {
    String data = Path.of(a[0], "dat", "eclipse").toAbsolutePath() + File.separator;
    Path scratch = Path.of(a[1]).toAbsolutePath();
    String[] args = Stream.of(a).skip(4).toArray(String[]::new);
    System.setProperty("osgi.os", "linux");
    System.setProperty("osgi.ws", "gtk");
    System.setProperty("osgi.arch", "x86");
    System.setProperty("osgi.noShutdown", "true");
    System.setProperty("dacapo.local.jre", data + "lib/rt.jar");
    FlatEclipse.start(Path.of(data, "eclipse"), scratch, "org.dacapo.eclipse",
        "-data", scratch.resolve("workspace").toString(), "-application", "org.dacapo.eclipse.Harness");
    EclipseStarter.run(a[2].equals("large") ? new String[] {data, "large", "unzip"} : new String[] {data, "unzip"});

    PrintStream stdout = System.out;
    File log = scratch.resolve("stdout.log").toFile();
    TeePrintStream out = new TeePrintStream(stdout, log);
    out.enableOutput(true);
    System.setOut(out);
    EclipseStarter.run(args);
    System.setOut(stdout);
    out.closeLog();
    EclipseStarter.run(new String[] {"teardown"});
    EclipseStarter.shutdown();

    // The harness's validation.
    String digest = Digest.toString(FileDigest.get(log.getPath(), true, false, scratch.toFile()));
    if (!digest.equals(a[3])) {
      System.err.println("Digest validation failed for stdout, expecting " + a[3] + " found " + digest);
    }
    return digest.equals(a[3]);
  }
}
