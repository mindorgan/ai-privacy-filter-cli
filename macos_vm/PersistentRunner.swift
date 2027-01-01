import Foundation
import Virtualization
import Darwin
final class FixedProxyListener: NSObject, VZVirtioSocketListenerDelegate {
    let port: UInt16
    private var active: [VZVirtioSocketConnection] = []
    init(port: UInt16) { self.port = port }
    func listener(_ listener: VZVirtioSocketListener, shouldAcceptNewConnection connection: VZVirtioSocketConnection,
                  from socketDevice: VZVirtioSocketDevice) -> Bool {
        guard connection.destinationPort == 4052, active.count < 16 else { return false }
        active.append(connection)
        DispatchQueue.global().async {
            let fd = Darwin.socket(AF_INET, SOCK_STREAM, 0)
            defer {
                if fd >= 0 { Darwin.close(fd) }
                DispatchQueue.main.async {
                    connection.close(); self.active.removeAll { $0 === connection }
                }
            }
            guard fd >= 0 else { return }
            var address = sockaddr_in()
            address.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
            address.sin_family = sa_family_t(AF_INET)
            address.sin_port = self.port.bigEndian
            address.sin_addr.s_addr = inet_addr("127.0.0.1")
            let rc = withUnsafePointer(to: &address) {
                $0.withMemoryRebound(to:sockaddr.self,capacity:1) { Darwin.connect(fd,$0,socklen_t(MemoryLayout<sockaddr_in>.size)) }
            }
            guard rc==0 else { return }
            let guest = connection.fileDescriptor
            var one:Int32=1
            for sock in [guest,fd] { _ = setsockopt(sock,SOL_SOCKET,SO_NOSIGPIPE,&one,socklen_t(MemoryLayout<Int32>.size)) }
            var channels=[pollfd(fd:guest,events:Int16(POLLIN),revents:0),pollfd(fd:fd,events:Int16(POLLIN),revents:0)]
            let endpoints=[guest,fd]
            var buffer=[UInt8](repeating:0,count:16384)
            while channels.contains(where:{$0.fd>=0}) {
                let ready = channels.withUnsafeMutableBufferPointer { poll($0.baseAddress,nfds_t($0.count),5000) }
                if ready <= 0 { break }
                for i in 0..<2 where channels[i].fd>=0 && channels[i].revents != 0 {
                    let n=read(endpoints[i],&buffer,buffer.count)
                    if n<=0 {
                        _ = shutdown(endpoints[1-i],SHUT_WR)
                        channels[i].fd = -1
                        continue
                    }
                    var offset=0
                    while offset<n {
                        let written=buffer.withUnsafeBytes { write(endpoints[1-i],$0.baseAddress!.advanced(by:offset),n-offset) }
                        if written<=0 { return }
                        offset+=written
                    }
                }
            }
        }
        return true
    }
}

// Host-initiated authenticated SSH transport; only bound to host loopback.
// It forwards bytes to one specific guest vsock port, never guest->host shell.
func relaySockets(_ a: Int32, _ b: Int32) {
    var one:Int32=1
    for sock in [a,b] {
        _ = setsockopt(sock,SOL_SOCKET,SO_NOSIGPIPE,&one,socklen_t(MemoryLayout<Int32>.size))
        let flags=fcntl(sock,F_GETFL)
        if flags>=0 { _ = fcntl(sock,F_SETFL,flags & ~O_NONBLOCK) }
    }
    let endpoints=[a,b]
    var channels=[pollfd(fd:a,events:Int16(POLLIN),revents:0),pollfd(fd:b,events:Int16(POLLIN),revents:0)]
    var buffer=[UInt8](repeating:0,count:16384)
    while channels.contains(where:{$0.fd>=0}) {
        let ready=channels.withUnsafeMutableBufferPointer { poll($0.baseAddress,nfds_t($0.count),-1) }
        if ready<=0 { break }
        for i in 0..<2 where channels[i].fd>=0 && channels[i].revents != 0 {
            let n=read(endpoints[i],&buffer,buffer.count)
            if n<0 && errno==EINTR {continue}
            if n<=0 { _ = shutdown(endpoints[1-i],SHUT_WR); channels[i].fd = -1; continue }
            var off=0
            while off<n {
                let wrote=buffer.withUnsafeBytes { write(endpoints[1-i],$0.baseAddress!.advanced(by:off),n-off) }
                if wrote<=0 { return }
                off+=wrote
            }
        }
    }
}
final class Life:NSObject,VZVirtualMachineDelegate {
    func guestDidStop(_ vm:VZVirtualMachine) { print("HOST: guest stopped cleanly"); fflush(stdout); exit(0) }
    func virtualMachine(_ vm:VZVirtualMachine,didStopWithError error:Error) {
        fputs("HOST: guest stopped with error \(error)\n",stderr); exit(1)
    }
}
guard [9,11].contains(CommandLine.arguments.count),
      let proxyPort=UInt16(CommandLine.arguments[6]),proxyPort>=1024,
      let sshPort=UInt16(CommandLine.arguments[7]),sshPort>=1024,
      ["initialize","reuse"].contains(CommandLine.arguments[8]) else {
    fputs("usage: persistent-runner Image initrd modloop data.img controlDir proxyPort sshPort initialize|reuse [absolute-project ro|rw]\n",stderr);exit(2)
}
let argv=CommandLine.arguments
let treeMode = argv.count == 11 && argv[9] == "--workspace-tree"
let config=VZVirtualMachineConfiguration()
config.cpuCount=2
config.memorySize=4*1024*1024*1024
let loader=VZLinuxBootLoader(kernelURL:URL(fileURLWithPath:argv[1]))
loader.initialRamdiskURL=URL(fileURLWithPath:argv[2])
loader.commandLine="console=hvc0 rdinit=/init panic=1 aipf_init=" + (argv[8]=="initialize" ? "1":"0") + (treeMode ? " aipf_tree=1" : (argv.count==11 ? " aipf_project=1 aipf_rw=" + (argv[10]=="rw" ? "1":"0") : ""))
config.bootLoader=loader
config.entropyDevices=[VZVirtioEntropyDeviceConfiguration()]
config.networkDevices=[]
config.socketDevices=[VZVirtioSocketDeviceConfiguration()]
config.storageDevices=[
    VZVirtioBlockDeviceConfiguration(attachment:try VZDiskImageStorageDeviceAttachment(url:URL(fileURLWithPath:argv[3]),readOnly:true)),
    VZVirtioBlockDeviceConfiguration(attachment:try VZDiskImageStorageDeviceAttachment(url:URL(fileURLWithPath:argv[4]),readOnly:false))]
let control=URL(fileURLWithPath:argv[5]).standardizedFileURL
let expected=URL(fileURLWithPath:argv[0]).standardizedFileURL.deletingLastPathComponent().appendingPathComponent("persistent/control").standardizedFileURL
guard control==expected,control.resolvingSymlinksInPath().path==expected.path else { fputs("HOST: unexpected control share\n",stderr);exit(2) }
let share=VZVirtioFileSystemDeviceConfiguration(tag:"aipfcontrol")
share.share=VZSingleDirectoryShare(directory:VZSharedDirectory(url:control,readOnly:true))
config.directorySharingDevices=[share]
if treeMode {
    struct ShareSpec: Decodable { let path:String; let read_only:Bool }
    struct Manifest: Decodable { let root:String; let guest_name:String; let projects:[String:ShareSpec]; let extras:[String:ShareSpec] }
    let manifest=try JSONDecoder().decode(Manifest.self,from:Data(argv[10].utf8))
    let home=FileManager.default.homeDirectoryForCurrentUser.resolvingSymlinksInPath()
    let root=URL(fileURLWithPath:manifest.root).standardizedFileURL
    guard root.resolvingSymlinksInPath().path == root.path,
          (root.path.hasPrefix(home.path+"/") || root.path.hasPrefix("/Volumes/")) else {
        fputs("HOST: invalid project root\n",stderr);exit(2)
    }
    var projects=[String:VZSharedDirectory]()
    for (name,spec) in manifest.projects {
        let path=root.appendingPathComponent(name)
        guard !name.hasPrefix("."), !name.contains("/"), !name.lowercased().hasPrefix("ai-privacy-filter"),
              path.path==spec.path,path.resolvingSymlinksInPath().path==path.path else {
            fputs("HOST: invalid tree project path\n",stderr);exit(2)
        }
        projects[name]=VZSharedDirectory(url:path,readOnly:spec.read_only)
    }
    let tree=VZVirtioFileSystemDeviceConfiguration(tag:"aipftree")
    tree.share=VZMultipleDirectoryShare(directories:projects)
    config.directorySharingDevices.append(tree)
    if !manifest.extras.isEmpty {
        var extras=[String:VZSharedDirectory]()
        for (name,spec) in manifest.extras {
            let path=URL(fileURLWithPath:spec.path).standardizedFileURL
            guard name.hasPrefix("share-"),!name.contains("/"),path.resolvingSymlinksInPath().path==path.path,
                  path.path.hasPrefix(home.path+"/") || path.path.hasPrefix("/Volumes/"),
                  !path.path.hasPrefix(root.path+"/"),path.path != root.path else {
                fputs("HOST: invalid extra share path\n",stderr);exit(2)
            }
            extras[name]=VZSharedDirectory(url:path,readOnly:spec.read_only)
        }
        let extra=VZVirtioFileSystemDeviceConfiguration(tag:"aipfextra")
        extra.share=VZMultipleDirectoryShare(directories:extras)
        config.directorySharingDevices.append(extra)
        loader.commandLine += " aipf_extra=1"
    }
} else if argv.count==11 {
    let target=URL(fileURLWithPath:argv[9]).standardizedFileURL.resolvingSymlinksInPath()
    let home=FileManager.default.homeDirectoryForCurrentUser.standardizedFileURL.resolvingSymlinksInPath()
    guard ["ro","rw"].contains(argv[10]),target.path.hasPrefix(home.path+"/"),
          target.pathComponents.count>=home.pathComponents.count+2 else {
        fputs("HOST: only an explicit nested home project allowed\n",stderr);exit(2)
    }
    let project=VZVirtioFileSystemDeviceConfiguration(tag:"aipfproject")
    project.share=VZSingleDirectoryShare(directory:VZSharedDirectory(url:target,readOnly:argv[10]=="ro"))
    config.directorySharingDevices.append(project)
}
let serial=VZVirtioConsoleDeviceSerialPortConfiguration()
serial.attachment=VZFileHandleSerialPortAttachment(fileHandleForReading:nil,fileHandleForWriting:.standardOutput)
config.serialPorts=[serial]
try config.validate()
let life=Life()
let vm=VZVirtualMachine(configuration:config)
vm.delegate=life
guard let device=vm.socketDevices.first as? VZVirtioSocketDevice else {exit(1)}
let proxy=FixedProxyListener(port:proxyPort)
let pl=VZVirtioSocketListener()
pl.delegate=proxy
device.setSocketListener(pl,forPort:4052)
let incoming=Darwin.socket(AF_INET,SOCK_STREAM,0)
guard incoming>=0 else {exit(1)}
var one:Int32=1
_ = setsockopt(incoming,SOL_SOCKET,SO_REUSEADDR,&one,socklen_t(MemoryLayout<Int32>.size))
var addr=sockaddr_in()
addr.sin_len=UInt8(MemoryLayout<sockaddr_in>.size)
addr.sin_family=sa_family_t(AF_INET);addr.sin_port=sshPort.bigEndian
addr.sin_addr.s_addr=inet_addr("127.0.0.1")
let bindResult=withUnsafePointer(to:&addr){ $0.withMemoryRebound(to:sockaddr.self,capacity:1) { Darwin.bind(incoming,$0,socklen_t(MemoryLayout<sockaddr_in>.size)) }}
guard bindResult==0,listen(incoming,16)==0 else {fputs("HOST: loopback SSH bind failed\n",stderr);exit(1)}
vm.start { result in
    if case .failure(let error)=result {fputs("HOST: start failed: \(error)\n",stderr);exit(1)}
    print("HOST: NIC-less persistent VM started; SSH loopback \(sshPort)");fflush(stdout)
}
let sshSlots = DispatchSemaphore(value:8)
DispatchQueue.global().async {
    while true {
        let client=accept(incoming,nil,nil)
        if client<0 {break}
        if sshSlots.wait(timeout:.now()) == .timedOut { Darwin.close(client); continue }
        Task { @MainActor in
            do {
                let guest=try await device.connect(toPort:4054)
                let guestFD=guest.fileDescriptor
                DispatchQueue.global().async {
                    relaySockets(client,guestFD)
                    Darwin.close(client)
                    sshSlots.signal()
                    DispatchQueue.main.async {guest.close()}
                }
            } catch { Darwin.close(client); sshSlots.signal() }
        }
    }
}
signal(SIGTERM,SIG_IGN)
signal(SIGINT,SIG_IGN)
let stop=DispatchSource.makeSignalSource(signal:SIGTERM,queue:.main)
let stopInt=DispatchSource.makeSignalSource(signal:SIGINT,queue:.main)
func requestStop() {
    Task { @MainActor in
        do {
            let socket=try await device.connect(toPort:4055)
            let msg=Array("AIPF-STOP\n".utf8)
            _ = msg.withUnsafeBytes {write(socket.fileDescriptor,$0.baseAddress,msg.count)}
            socket.close()
        } catch { fputs("HOST: guest stop channel unavailable; trying VM requestStop\n",stderr); try? vm.requestStop() }
    }
    DispatchQueue.main.asyncAfter(deadline:.now()+12) {
        fputs("HOST: graceful stop timed out; stopping VM\n",stderr)
        vm.stop {_ in exit(1)}
    }
}
stop.setEventHandler(handler:requestStop);stop.resume()
stopInt.setEventHandler(handler:requestStop);stopInt.resume()
dispatchMain()
