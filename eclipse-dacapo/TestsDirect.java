import java.nio.file.Path;
import java.util.stream.Stream;
import org.eclipse.core.runtime.adaptor.EclipseStarter;

/**
 * Runs an Eclipse test suite as org.eclipse.core.launcher.Main does, with classes on the application class path.
 *
 * usage: TestsDirect HOME SCRATCH TEST_BUNDLE ARG...   (the arguments of org.eclipse.test.coretestapplication)
 */
public final class TestsDirect {
  public static void main(String[] a) {
    int failed = 1;
    try {
      Path scratch = Path.of(a[1]).toAbsolutePath();
      Stream<String> args = Stream.of("-data", scratch.resolve("workspace").toString(), "-application",
          "org.eclipse.test.coretestapplication", "-testPluginName", a[2]);
      FlatEclipse.start(Path.of(a[0]).toAbsolutePath(), scratch, a[2],
          Stream.concat(args, Stream.of(a).skip(3)).toArray(String[]::new));
      failed = EclipseStarter.run(null) instanceof Integer i ? i : 0;
      EclipseStarter.shutdown();
    } catch (Throwable t) {
      t.printStackTrace();
    }
    System.exit(failed);
  }
}
