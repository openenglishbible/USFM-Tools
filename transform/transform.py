import getopt
import importlib
import logging
import os
import subprocess
import sys

# Set Path for files in support/
rootdiroftools = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(rootdiroftools,'support'))
# Targets that still run if asked for, but are no longer looked after
archiveddir = os.path.join(rootdiroftools, 'support', 'archived')
sys.path.append(archiveddir)

# LOGGING
import sharedLogger

import rendererConfig

def runscript(c, prefix='', repeatFilter = ''):
    logging.debug(prefix + ':: ' + c)
    pp = subprocess.Popen([c], shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.PIPE, text=True)
    (result, stderrdata) = pp.communicate()
    print(result)
    if not len(stderrdata) == 0:
        print(stderrdata)
    if not repeatFilter == '' and not stderrdata.find(repeatFilter) == -1:
        runscript(c, prefix, repeatFilter)
        return
    if pp.returncode != 0:
        raise RuntimeError('Command failed with status %d: %s' % (pp.returncode, c))

def buildLout(usfmDir, builtDir, buildName):
    import loutRenderer
 
    print('#### Building Lout...')

    # Prepare
    print('     Clean working dir')
    runscript('rm "' + builtDir + '/working/lout/*"', '       ')

    # Convert to Lout
    print('     Converting to Lout')
    ensureOutputDir(builtDir + '/working/lout')
    c = loutRenderer.LoutRenderer(usfmDir, builtDir + '/working/lout/' + buildName + '.lout')
    c.render()
    
    # Run Lout
    print('     Copying support files')
    runscript('cp support/archived/lout/oebbook working/lout', '       ')
    print('     Running Lout')
    runscript('cd "' + builtDir + '/working/lout"; lout "./' + buildName + '.lout" > "' + buildName + '.ps"', '       ', repeatFilter='unresolved cross reference')
    print('     Running ps2pdf')
    runscript('cd "' + builtDir + '/working/lout"; ps2pdf -dDEVICEWIDTHPOINTS=432 -dDEVICEHEIGHTPOINTS=648 "' + buildName + '.ps" "' + buildName + '.pdf" ', '       ')
    print('     Copying into builtDir')
    runscript('cp "' + builtDir + '/working/lout/' + buildName + '.pdf" "' + builtDir + '/' + buildName + '.pdf" ', '       ')

def buildReader(usfmDir, builtDir, buildName, order="normal"):
    import readerise
    # Convert to js for online reader
    print('#### Building for Reader...')
    ensureOutputDir(builtDir + 'en_oeb')
    c = readerise.ReaderRenderer(usfmDir, builtDir + '/' + buildName + '.js')
    c.render(order)

def buildMediawiki(usfmDir, builtDir, buildName):
    import mediawikiPrinter
    # Convert to MediaWiki format for Door43
    print('#### Building for Mediawiki...')
    # Check output directory
    ensureOutputDir(builtDir + '/mediawiki')
    mediawikiPrinter.Transform().setupAndRun(usfmDir, builtDir + '/mediawiki')

def ensureOutputDir(dir):
    if not os.path.exists(dir):
        os.makedirs(dir)

savedCWD = ''
def saveCWD():    global savedCWD ; savedCWD = os.getcwd() ; os.chdir(rootdiroftools)
def restoreCWD(): os.chdir(savedCWD)
    
def targetsIn(directory):
    return sorted(f[:-len('Renderer.py')] for f in os.listdir(directory) if f.endswith('Renderer.py'))

def availableTargets():
    return [t for t in targetsIn(os.path.join(rootdiroftools, 'support')) if t != 'abstract']

def archivedTargets():
    return targetsIn(archiveddir) + ['reader', 'mediawiki']

def main(argv):
    if argv == []:
        usage()
        sys.exit(0)
 
    oebFlag = False
    strictFlag = True
    order="normal"
    targets = usfmDir = buildDir = buildName = None
    # Default config if not overriden later
    config = rendererConfig.RendererConfig(os.path.join(rootdiroftools, 'default.config'))
    try:
        opts, args = getopt.getopt(argv, "ht:u:b:n:or:c:s", ["help", "target=", "usfmDir=", "builtDir=", "name=","oeb","order=","config=","strict","lenient"])
    except getopt.GetoptError as e:
        print(e)
        usage()
        sys.exit(2)
    for opt, arg in opts:
        if opt in ("-h", "--help"):
            return usage()
        elif opt in ("-t", "--target"):
            targets =  arg
        elif opt in ("-u", "--usfmDir"):
            usfmDir = os.path.abspath(arg)
        elif opt in ("-b", "--builtDir"):
            buildDir = os.path.abspath(arg)
        elif opt in ("-n", "--name"):
            buildName = arg
        elif opt in ("-r", "--order"):
            order = arg
        elif opt in ("-o", "--oeb"):
            oebFlag = True
        elif opt in ("-s", "--strict"):
            strictFlag = True           # as it is anyway
        elif opt == "--lenient":
            strictFlag = False
        elif opt in ("-c", "--config"):
            if not os.path.isfile(arg):
                print('There is no config file ' + os.path.abspath(arg))
                sys.exit(2)
            config = rendererConfig.RendererConfig(os.path.abspath(arg), os.path.join(rootdiroftools, 'default.config'))
        else:
            usage()

    if not (targets and usfmDir and buildDir and buildName):
        usage()
        sys.exit(2)

    if targets not in availableTargets() + archivedTargets():
        print("There is no target '%s'. Choose one of: %s" % (targets, ', '.join(availableTargets())))
        sys.exit(2)
    if not os.path.isdir(usfmDir):
        print('There is no directory ' + usfmDir)
        sys.exit(2)

    # START
    saveCWD()
    logger = sharedLogger.initLogger(config.get("General", "logLevel"))

    if targets in archivedTargets():
        logger.warning('The %s target is archived and no longer maintained' % targets)

    ok = True
    if targets == 'reader':
        buildReader(usfmDir, buildDir, buildName)
    elif targets == 'mediawiki':
        buildMediawiki(usfmDir, buildDir, buildName)
    elif targets == 'lout':
        buildLout(usfmDir, buildDir, buildName)
    else:
        try:
            m = importlib.import_module(targets + 'Renderer')
            ensureOutputDir(buildDir)
            c = m.Renderer(usfmDir, buildDir, buildName, config)
            if oebFlag is True: c.setOEBFlag()
            c.render()
            lost = getattr(c, 'unhandledLost', [])
            if lost and strictFlag:
                for tokenType, value in lost[:10]:
                    logger.error('Text lost, as this target does not support \\%s: %r' % (tokenType, value))
                logger.error('%d piece(s) of text lost. Use --lenient to allow this' % len(lost))
                ok = False
        except Exception as e:
            logger.exception('ERROR IN BUILD')
            ok = False

    logger.debug('Finished.')
    restoreCWD()
    if not ok:
        sys.exit(1)

def usage():
    print("""
        USFM-Tools
        ----------

        Makes other formats from USFM.

        --target=       one of: %s
        --usfmDir=      directory of .usfm files
        --builtDir=     directory to build in
        --name=         name for the built files, without an ending
        --config=       settings. default.config has them all, and is used for any that are not there
        --lenient       allow text to be lost, if the target does not support its marker
        -h or --help    for these options

    """ % ', '.join(availableTargets()))

if __name__ == "__main__":
    main(sys.argv[1:])
